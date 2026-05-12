import setuptools

setuptools.setup(
    name='app',
    version='1.0',
    packages=setuptools.find_packages(),
    install_requires=[
        'Flask==2.2.2',
        'Flask-SQLAlchemy==2.5.1',
        'Werkzeug==2.2.2',
        'pytest==7.1.2'
    ],
    include_package_data=True,
)