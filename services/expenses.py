

def expense_dict():
    """
    Function that returns a dict with companies and expected number of bills for each
    reporting period
    """
    return {
        'פלאפון תקשורת בע"מ': 2,
        'תאומי אורלי': 2,
        'פז חברת נפט בע"מ': 0,
        'אלקטרה פאוור סופרגז בע"מ': 1,
        'מי  מודיעין בע"מ': 1,
        'סלופארק טכנולוגיות': 2,
        'בזק החברה הישראלית לתקשורת בע"מ': 2,
        'דרך ארץ הייווייז (1997) בע"מ': 2,
        'חברת החשמל לישראל בעמ': 1,
        'ביטוח לאומי': 2,
        'רשות המיסים - מס הכנסה': 1,
        'רשות המיסים - מע"מ': 1,
        'איתוראן': 2,
    }


def check_number_of_expenses(expenses: list[dict]) -> dict[str, dict[str, int]]:
    """
    This function checks the number of bills for companies in expense_dict
    and returns a dict with companies and their bill counts, along with expected counts:
    {
    'פלאפון תקשורת בע"מ': {"expected": 2, "actual": 1, "missing": 1},
    'חברת החשמל לישראל בעמ': {"expected": 1, "actual": 0, "missing": 1},
}
    """
    expected = expense_dict()

    # Count actual expenses per supplier
    actual_counts = {}
    for expense in expenses:
        supplier_name = expense.get("supplier", {}).get("name", "")
        if supplier_name:
            actual_counts[supplier_name] = actual_counts.get(supplier_name, 0) + 1

    result = {}

    # Check all expected suppliers
    for supplier, expected_count in expected.items():
        actual = actual_counts.get(supplier, 0)
        result[supplier] = {
            "expected": expected_count,
            "actual": actual,
            "missing": max(0, expected_count - actual),
        }

    # Check for unexpected suppliers
    for supplier, actual in actual_counts.items():
        if supplier not in expected:
            result[supplier] = {
                "expected": None,  # signals "not in expected dict"
                "actual": actual,
                "missing": 0,
            }

    return result


def calc_other_expenses(expenses: list[dict]) -> dict[str, int]:
    """
    Calculates the total amount of expenses without documents, grouped by supplier.
    """
    other_expenses = {}
    for expense in expenses:
        supplier_name = expense.get("supplier", {}).get("name", "Unknown Supplier")
        amount = expense.get("amount", 0)
        other_expenses[supplier_name] = other_expenses.get(supplier_name, 0) + amount
    return other_expenses
