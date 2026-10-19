# LedgerForge

LedgerForge is a FastAPI-based employee management system starter project. It provides a foundation for building employee, department, role, and related management APIs.

## Project Setup — Run in 10 Steps

### Prerequisites
- Python 3.12 or a compatible project-supported Python version
- Git
- PowerShell (Windows)

### 1. Open the project directory

```powershell
cd D:\ledgerforge
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

### 3. Activate the virtual environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```powershell
pip install -r requirements.txt
```

### 5. Create the environment file

```powershell
Copy-Item .env.example .env
```

Update `.env` with the appropriate local settings. Never commit `.env` to Git.

### 6. Seed the database

```powershell
python -m scripts.seed
```

### 7. Start the FastAPI development server

```powershell
uvicorn app.main:app --reload
```

### 8. Open the API documentation

Visit [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### 9. Test the departments endpoint

In Swagger UI, expand `GET /departments`, select **Try it out**, and click **Execute** to view the response.

### 10. Run the automated tests

Open another terminal in the project directory, activate the virtual environment, and run:

```powershell
pytest
```

## Current Features

- FastAPI application
- Department model and API endpoint
- CSV-based seed data
- Automated tests

## Development Guidelines

- Never commit `.env` or credentials.
- Create a separate Git branch for each task, such as `lf-02-employee-model`.
- Write tests for every new endpoint.
- Run the test suite before committing changes.

## Repository

GitHub: https://github.com/harsenth12/ledgerforge

## Version

`v0.0.1`
