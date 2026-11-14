# Nullable Columns — Explanation

1. `employees.manager_id` is nullable because top-level employees may not have a manager.
2. `employees.exit_date` and `employee_assignments.effective_to` are nullable because current employees or active assignments may not have an end date yet.
3. Optional employee details such as `gender`, `work_mode`, and `highest_education` are nullable because this information may not always be available.