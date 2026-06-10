from flask import Flask
import os

from app.config import PORT, DEBUG, BASE_DIR


def create_app():
    app = Flask(__name__, static_folder=os.path.join(BASE_DIR, 'static'))

    from app.routes import api
    app.register_blueprint(api, url_prefix='/api')

    @app.route('/')
    def index():
        return {
            'name': 'Funnel Analytics API',
            'version': '1.0.0',
            'endpoints': {
                'funnel': '/api/funnel',
                'segment': '/api/segment',
                'attribution': '/api/attribution',
                'cohort': '/api/cohort',
                'impact': '/api/impact/feature-importance',
                'anomaly': '/api/anomaly/check',
                'report': '/api/report/generate',
                'health': '/api/health',
            }
        }

    return app
