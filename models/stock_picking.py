from odoo import fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    envio_nombre = fields.Char('Destinatario')
    envio_rut = fields.Char('RUT destinatario')
    envio_direccion = fields.Char('Dirección de envío')
    envio_comuna = fields.Char('Comuna')
    envio_region = fields.Char('Región / Ciudad')
    envio_telefono = fields.Char('Teléfono')
    envio_notas = fields.Text('Notas de envío')
