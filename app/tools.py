# Copyright 2026 Google LLC
# Licensed under the Apache License, Version 2.0 (the "License");

from google.adk.tools import ToolContext
from . import db

def check_inventory(item_type: str) -> dict:
    """Checks the real-time stock level for a specific type of work-from-home accessory.

    Args:
        item_type: The category of accessory. Must be one of:
                   'monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones'.

    Returns:
        A dictionary containing the status, the accessory category, and the current stock count.
    """
    cleaned_item = item_type.lower().strip()
    stock = db.get_inventory_stock(cleaned_item)
    if stock == -1:
        return {
            "status": "error",
            "message": f"Accessory category '{item_type}' is invalid. Please specify 'monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', or 'earphones'."
        }
    return {
        "status": "success",
        "item_type": cleaned_item,
        "stock_count": stock
    }

def submit_request(
    item_type: str,
    request_type: str,
    reason: str,
    tool_context: ToolContext
) -> dict:
    """Submits an accessories request or replacement on behalf of the logged-in employee.

    Args:
        item_type: The accessory requested ('monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones').
        request_type: The nature of the request. Must be 'new' or 'replacement'.
        reason: The employee's reason/explanation for requesting this accessory.

    Returns:
        A dictionary with the submission results, including the request ID and final status.
    """
    employee_email = tool_context.state.get("user_email")
    if not employee_email:
        return {
            "status": "error",
            "message": "Unauthorized: No employee email found in the session context. Make sure you are logged in."
        }

    cleaned_item = item_type.lower().strip()
    cleaned_req = request_type.lower().strip()
    
    if cleaned_req not in ["new", "replacement"]:
        return {
            "status": "error",
            "message": f"Invalid request type '{request_type}'. Must be either 'new' or 'replacement'."
        }

    # Delegate request creation to db handler
    result = db.create_request(employee_email, cleaned_item, cleaned_req, reason)
    return result
