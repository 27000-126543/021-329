from setuptools import setup, find_packages

setup(
    name="pipe-checker",
    version="1.0.0",
    description="管综排布检查工具 - 机电管线交付前轻量自检工具",
    author="Design Institute BIM Team",
    packages=find_packages(),
    python_requires=">=3.8",
    install_requires=[
        "click>=8.0.0",
        "pandas>=1.3.0",
        "openpyxl>=3.0.0",
        "rich>=10.0.0",
    ],
    entry_points={
        "console_scripts": [
            "pipe-checker=pipe_checker.cli:main",
        ],
    },
)
