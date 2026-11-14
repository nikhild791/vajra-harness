from setuptools import setup, find_packages

setup(
    name="vajra",
    version="0.1.0",
    packages=find_packages(),
    package_data={"Vajra": ["assets/*"]},
    install_requires=[
        "python-dotenv",
        "openai>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "vajra = Vajra.cli:main",
        ],
    },
)
