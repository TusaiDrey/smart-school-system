import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = "smartschool-secret-key"

    DATABASE = os.path.join(BASE_DIR, 'database', 'app.db')

    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'images')