from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..wizard.envio_wizard import formatear_rut, rut_valido


@tagged('post_install', '-at_install', 'envio_rapido')
class TestEnvioRapido(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wh = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock_loc = cls.wh.lot_stock_id
        cls.prod_a = cls.env['product.product'].create({
            'name': 'Polera test', 'detailed_type': 'product', 'barcode': '7801234567890'})
        cls.prod_b = cls.env['product.product'].create({
            'name': 'Gorro test', 'detailed_type': 'product'})
        Quant = cls.env['stock.quant']
        Quant._update_available_quantity(cls.prod_a, cls.stock_loc, 10)
        Quant._update_available_quantity(cls.prod_b, cls.stock_loc, 5)

    def _wizard(self, lines, rut='7.654.321-6', **kw):
        vals = {
            'nombre': 'Juan Pérez', 'rut': rut, 'direccion': 'Av. Siempre Viva 742',
            'comuna': 'Maipú', 'region': 'Región Metropolitana', 'telefono': '+56 9 1234 5678',
            'line_ids': [(0, 0, {'product_id': p.id, 'cantidad': q}) for p, q in lines],
        }
        vals.update(kw)
        return self.env['envio.rapido.wizard'].create(vals)

    def _qty(self, product):
        return product.with_context(location=self.stock_loc.id).qty_available

    def test_rut(self):
        self.assertTrue(rut_valido('12.345.678-5'))
        self.assertTrue(rut_valido('11111111-1'))
        self.assertFalse(rut_valido('12.345.678-9'))
        self.assertFalse(rut_valido('abc'))
        self.assertEqual(formatear_rut('123456785'), '12.345.678-5')

    def test_envio_descuenta_stock(self):
        action = self._wizard([(self.prod_a, 3), (self.prod_b, 2), (self.prod_a, 1)]).action_confirmar()
        self.assertEqual(action['report_name'], 'envio_rapido.report_etiqueta_envio')
        picking = self.env['stock.picking'].search([('envio_rut', '=', '7.654.321-6')])
        self.assertEqual(len(picking), 1)
        self.assertEqual(picking.state, 'done')
        self.assertEqual(picking.envio_comuna, 'Maipú')
        # Las líneas del mismo producto se agrupan
        self.assertEqual(len(picking.move_ids), 2)
        self.assertEqual(self._qty(self.prod_a), 6)
        self.assertEqual(self._qty(self.prod_b), 3)

    def test_cliente_se_reutiliza_por_rut(self):
        self._wizard([(self.prod_a, 1)]).action_confirmar()
        self._wizard([(self.prod_b, 1)], rut='76543216', direccion='Otra calle 123').action_confirmar()
        partners = self.env['res.partner'].search([('ref', '=', '7.654.321-6')])
        self.assertEqual(len(partners), 1)
        self.assertEqual(partners.street, 'Otra calle 123')

    def test_stock_insuficiente(self):
        with self.assertRaisesRegex(UserError, 'Stock insuficiente'):
            self._wizard([(self.prod_b, 6)]).action_confirmar()
        self.assertEqual(self._qty(self.prod_b), 5)

    def test_rut_invalido(self):
        with self.assertRaisesRegex(UserError, 'no es válido'):
            self._wizard([(self.prod_a, 1)], rut='12.345.678-9').action_confirmar()

    def test_sin_productos(self):
        with self.assertRaisesRegex(UserError, 'al menos un producto'):
            self._wizard([]).action_confirmar()

    def test_pdf_etiqueta(self):
        self._wizard([(self.prod_a, 2)]).action_confirmar()
        picking = self.env['stock.picking'].search([('envio_rut', '=', '7.654.321-6')])
        html = self.env['ir.actions.report']._render_qweb_html(
            'envio_rapido.report_etiqueta_envio', picking.ids)[0].decode()
        for texto in ('Juan Pérez', '7.654.321-6', 'Maipú', 'Polera test', picking.name):
            self.assertIn(texto, html)
