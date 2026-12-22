{
    "name": "Lens Dashboards",
    "summary": "Build interactive dashboards with live previews and Arabic or English requests",
    "version": "18.0.1.2.0",
    "category": "Productivity",
    "license": "LGPL-3",
    "author": "Lens Dashboards",
    "depends": ["base", "web"],
    "data": [
        "security/ir.model.access.csv",
        "security/dashboard_rules.xml",
        "views/dashboard.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "lens_dashboard/static/src/*.js",
            "lens_dashboard/static/src/*.xml",
            "lens_dashboard/static/src/*.scss",
        ],
    },
    "application": True,
    "installable": True,
}
