{
    'name': 'Envío rápido con etiqueta 100x150',
    'version': '17.0.1.0.0',
    'summary': 'Ingresa destinatario y productos, descuenta stock e imprime etiqueta de envío 100x150',
    'category': 'Inventory',
    'depends': ['stock'],
    'data': [
        'security/ir.model.access.csv',
        'report/envio_report.xml',
        'views/stock_picking_views.xml',
        'wizard/envio_wizard_views.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
