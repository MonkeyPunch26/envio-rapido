from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


def _limpiar_rut(rut):
    return (rut or '').replace('.', '').replace('-', '').replace(' ', '').upper()


def rut_valido(rut):
    r = _limpiar_rut(rut)
    if len(r) < 2 or not r[:-1].isdigit():
        return False
    cuerpo, dv = r[:-1], r[-1]
    suma, mult = 0, 2
    for c in reversed(cuerpo):
        suma += int(c) * mult
        mult = 2 if mult == 7 else mult + 1
    res = 11 - suma % 11
    dv_calc = {11: '0', 10: 'K'}.get(res, str(res))
    return dv == dv_calc


def formatear_rut(rut):
    r = _limpiar_rut(rut)
    cuerpo, dv = r[:-1], r[-1]
    return '{:,}'.format(int(cuerpo)).replace(',', '.') + '-' + dv


class EnvioRapidoWizard(models.TransientModel):
    _name = 'envio.rapido.wizard'
    _description = 'Envío rápido'

    partner_id = fields.Many2one('res.partner', 'Cliente existente',
                                 help='Opcional: si lo eliges se rellenan los datos.')
    nombre = fields.Char('Nombre destinatario', required=True)
    rut = fields.Char('RUT', required=True)
    direccion = fields.Char('Dirección', required=True)
    comuna = fields.Char('Comuna', required=True)
    region = fields.Char('Región / Ciudad')
    telefono = fields.Char('Teléfono')
    notas = fields.Text('Notas')
    line_ids = fields.One2many('envio.rapido.line', 'wizard_id', 'Productos')

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        p = self.partner_id
        if p:
            self.nombre = p.name
            self.rut = p.ref or p.vat or False
            self.direccion = p.street
            self.comuna = p.city
            self.region = p.state_id.name or False
            self.telefono = p.mobile or p.phone

    def _tipo_salida(self):
        wh = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1)
        if not wh or not wh.out_type_id:
            raise UserError(_('No se encontró un almacén con tipo de operación de salida.'))
        return wh.out_type_id

    def action_confirmar(self):
        self.ensure_one()
        if not rut_valido(self.rut):
            raise UserError(_('El RUT "%s" no es válido.') % self.rut)
        rut = formatear_rut(self.rut)
        lines = self.line_ids.filtered(lambda l: l.product_id and l.cantidad > 0)
        if not lines:
            raise UserError(_('Agrega al menos un producto con cantidad mayor a 0.'))

        ptype = self._tipo_salida()
        src = ptype.default_location_src_id
        dest = self.env.ref('stock.stock_location_customers')

        # Agrupar por producto y revisar stock disponible en la ubicación de origen
        cant = defaultdict(float)
        for l in lines:
            cant[l.product_id] += l.cantidad
        faltan = []
        for prod, qty in cant.items():
            disp = prod.with_context(location=src.id).qty_available
            if float_compare(disp, qty, precision_rounding=prod.uom_id.rounding) < 0:
                faltan.append('%s: pides %s, hay %s' % (prod.display_name, qty, disp))
        if faltan:
            raise UserError(_('Stock insuficiente:\n') + '\n'.join(faltan))

        # Cliente: usar el elegido o buscar por RUT, si no crear uno nuevo
        partner = self.partner_id or self.env['res.partner'].search(
            [('ref', '=', rut)], limit=1)
        vals_partner = {
            'name': self.nombre, 'ref': rut, 'street': self.direccion,
            'city': self.comuna, 'phone': self.telefono,
        }
        if partner:
            partner.write(vals_partner)
        else:
            partner = self.env['res.partner'].create(vals_partner)

        picking = self.env['stock.picking'].create({
            'picking_type_id': ptype.id,
            'partner_id': partner.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'origin': _('Envío rápido'),
            'envio_nombre': self.nombre,
            'envio_rut': rut,
            'envio_direccion': self.direccion,
            'envio_comuna': self.comuna,
            'envio_region': self.region,
            'envio_telefono': self.telefono,
            'envio_notas': self.notas,
            'move_ids': [(0, 0, {
                'name': prod.display_name,
                'product_id': prod.id,
                'product_uom_qty': qty,
                'product_uom': prod.uom_id.id,
                'location_id': src.id,
                'location_dest_id': dest.id,
            }) for prod, qty in cant.items()],
        })
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        res = picking.with_context(skip_backorder=True, skip_sms=True,
                                   picking_ids_not_to_backorder=picking.ids).button_validate()
        if res is not True or picking.state != 'done':
            raise UserError(_('No se pudo validar la salida %s. Revisa el producto '
                              '(¿tiene lotes o números de serie?).') % picking.name)

        return self.env.ref('envio_rapido.action_report_etiqueta_envio').report_action(picking, config=False)


class EnvioRapidoLine(models.TransientModel):
    _name = 'envio.rapido.line'
    _description = 'Línea de envío rápido'

    wizard_id = fields.Many2one('envio.rapido.wizard', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Producto', required=True,
                                 domain=[('detailed_type', '=', 'product')])
    disponible = fields.Float(related='product_id.qty_available', string='Stock')
    cantidad = fields.Float('Cantidad', default=1.0, required=True)
