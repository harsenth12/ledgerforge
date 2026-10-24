from pydantic import BaseModel, ConfigDict
class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    department_id: str
    department_name: str
    cost_center: str
    description: str | None = None

from datetime import date
from pydantic import EmailStr, Field, ConfigDict
from decimal import Decimal

class EmployeeCreate(BaseModel):
    employee_id: str = Field(min_length=1, max_length=20)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    full_name: str = Field(min_length=1, max_length=200)
    work_email: EmailStr
    hire_date: date
    employment_status: str = Field(min_length=1, max_length=30)
    employment_type: str = Field(min_length=1, max_length=30)
    department_id: str = Field(min_length=1, max_length=10)
    role_id: str = Field(min_length=1, max_length=10)
    manager_id: str | None = None
    work_location: str | None = Field(default=None, max_length=100)
    work_mode: str | None = Field(default=None, max_length=30)


class EmployeeUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    work_email: EmailStr | None = None
    hire_date: date | None = None
    employment_status: str | None = Field(default=None, min_length=1, max_length=30)
    employment_type: str | None = Field(default=None, min_length=1, max_length=30)
    department_id: str | None = Field(default=None, min_length=1, max_length=10)
    role_id: str | None = Field(default=None, min_length=1, max_length=10)
    manager_id: str | None = None
    work_location: str | None = Field(default=None, max_length=100)
    work_mode: str | None = Field(default=None, max_length=30)


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    employee_id: str
    first_name: str
    last_name: str
    full_name: str
    work_email: str
    hire_date: date
    exit_date: date | None = None
    employment_status: str
    employment_type: str
    department_id: str
    role_id: str
    manager_id: str | None = None
    work_location: str | None = None
    work_mode: str | None = None
class SalaryComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    component_id: str
    component_name: str
    component_type: str
    monthly_amount: Decimal
    effective_from: date
    effective_to: date | None = None


class SalaryRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    revision_id: str
    employee_id: str
    effective_from: date
    revision_reason: str
    previous_annual_fixed: Decimal | None = None
    new_annual_fixed: Decimal
    pct_change: Decimal | None = None
    role_id_after: str | None = None
class SalaryComponentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    component_id: str
    component_name: str
    component_type: str
    monthly_amount: Decimal
    effective_from: date
    effective_to: date | None = None


class SalaryRevisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    revision_id: str
    employee_id: str
    effective_from: date
    revision_reason: str
    previous_annual_fixed: Decimal | None = None
    new_annual_fixed: Decimal
    pct_change: Decimal | None = None
    role_id_after: str | None = None