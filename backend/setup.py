from setuptools import setup, find_packages

setup(
    name="piano-auto-page-turner-backend",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "fastapi>=0.111.0",
        "uvicorn[standard]>=0.30.0",
        "websockets>=12.0",
        "python-multipart>=0.0.9",
        "aiofiles>=23.2.1",
        "pydantic>=2.7.0",
        "pydantic-settings>=2.2.1",
        "librosa>=0.10.2",
        "pretty-midi>=0.2.10",
        "numpy>=1.26.4",
        "scipy>=1.13.0",
        "sounddevice>=0.4.6",
        "yt-dlp>=2024.5.27",
        "scikit-learn>=1.4.0",
        "matplotlib>=3.8.0",
    ],
    python_requires=">=3.12",
)