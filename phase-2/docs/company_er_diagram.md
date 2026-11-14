# LedgerForge — Company ER Diagram

```mermaid
erDiagram
    DEPARTMENTS ||--o{ ROLES : contains
    DEPARTMENTS ||--o{ EMPLOYEES : has
    ROLES ||--o{ EMPLOYEES : assigned_to
    EMPLOYEES o|--o{ EMPLOYEES : manages
    EMPLOYEES ||--o{ EMPLOYEE_ASSIGNMENTS : has_history
    DEPARTMENTS ||--o{ EMPLOYEE_ASSIGNMENTS : records
    ROLES ||--o{ EMPLOYEE_ASSIGNMENTS : records

    DEPARTMENTS {
        string department_id PK
        string department_name
        string cost_center
        string description
    }

    ROLES {
        string role_id PK
        string department_id FK
        string role_title
        int level
        string grade
    }

    EMPLOYEES {
        string employee_id PK
        string department_id FK
        string role_id FK
        string manager_id FK
        string work_email
        date hire_date
        date exit_date
    }

    EMPLOYEE_ASSIGNMENTS {
        string assignment_id PK
        string employee_id FK
        string department_id FK
        string role_id FK
        string manager_id FK
        date effective_from
        date effective_to
    }