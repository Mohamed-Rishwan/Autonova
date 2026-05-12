# ... (existing code)

    @pytest.fixture
    def client(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///test.db'
        with app.app_context():
            db.create_all()
        yield app.test_client()
        with app.app_context():
            db.session.remove()
            db.drop_all()

# ... (existing code)