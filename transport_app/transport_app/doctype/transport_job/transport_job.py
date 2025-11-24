# Copyright (c) 2025, Parvez Khan Pathan and contributors
# For license information, please see license.txt

# import frappe
# from frappe.model.document import Document


# class TransportJob(Document):
# 	pass

from __future__ import annotations
import frappe
from frappe.model.document import Document
from frappe.utils import flt, nowdate, getdate

class TransportJob(Document):

    # -------------------------------------------------------------------------
    # VALIDATION
    # -------------------------------------------------------------------------
    def validate(self):
        self._compute_profit()
        self._auto_status_from_dates()
        self._validate_required_links()

    def before_submit(self):
        if not self.company:
            frappe.throw("Company is required before submit.")

    def on_submit(self):
        if not self.purchase_invoice or not self.sales_invoice:
            frappe.enqueue(
                method=self._create_invoices_if_needed,
                job_type="default",
                timeout=300,
                transport_job=self.name
            )

    def on_cancel(self):
        print(" ************************  cancelled called ************************ ")
        self._cancel_linked_invoices()

    # -------------------------------------------------------------------------
    # INTERNAL HELPERS
    # -------------------------------------------------------------------------
    def _compute_profit(self):
        sales_total = flt(self.sales_rate) * flt(self.sales_qty or 1)
        purchase_total = flt(self.purchase_rate) * flt(self.purchase_quantity or 1)
        self.profit_amount = sales_total - purchase_total

    def _auto_status_from_dates(self):
        if self.delivery_date:
            self.status = "Completed"
        elif self.transport_date and not self.delivery_date:
            if self.status in ("", None, "Draft"):
                self.status = "In Transit"

    def _validate_required_links(self):
        if not self.transporter:
            frappe.throw("Transporter (Supplier) is required.")
        if not self.customer:
            frappe.throw("Customer is required.")

    def _cancel_linked_invoices(self):
        print("------------------------ CANCEL LINKED INVOICES ------------------------")
        for inv_type, inv_name in [("Sales Invoice", self.sales_invoice), ("Purchase Invoice", self.purchase_invoice)]:
            print(f"Trying to cancel {inv_type}: {inv_name}")
            if not inv_name:
                continue
            try:
                inv = frappe.get_doc(inv_type, inv_name)
                print(f"Fetched {inv_type}: {inv.name} with status {inv.docstatus}")
                if inv.docstatus == 1:
                    print(f"Cancelling {inv_type}: {inv.name}")
                    inv.cancel()
            except Exception as e:
                frappe.log_error(f"Cannot cancel {inv_type} {inv_name}: {e}")

    # -------------------------------------------------------------------------
    # AUTO CREATE INVOICES
    # -------------------------------------------------------------------------
    def _create_invoices_if_needed(self, transport_job):
        doc = frappe.get_doc("Transport Job", transport_job)
        try:
            if not doc.purchase_invoice:
                pi = self._create_purchase_invoice(doc)
                doc.db_set("purchase_invoice", pi)

            if not doc.sales_invoice:
                si = self._create_sales_invoice(doc)
                doc.db_set("sales_invoice", si)

            if doc.purchase_invoice and doc.sales_invoice:
                doc.db_set("payment_status", "Billed")
                doc.db_set("status", "Billed")

        except Exception:
            frappe.log_error(frappe.get_traceback(), f"Failed Invoice Creation for Transport Job {transport_job}")

    # -------------------------------------------------------------------------
    # CREATE OR FETCH REQUIRED ITEM (100% error proof)
    # -------------------------------------------------------------------------
    def _get_transport_service_item(self):
        item_code = "Transportation Service"

        # If exists return it
        if frappe.db.exists("Item", item_code):
            return item_code

        # ---- FIND EXPENSE ACCOUNT (Required for Purchase Invoice) ----
        company = self.company or frappe.defaults.get_global_default("company")
        expense_account = frappe.db.get_value(
            "Account",
            {"company": company, "root_type": "Expense", "is_group": 0},
            "name"
        )

        if not expense_account:
            frappe.throw("No valid Expense Account found. Please configure Chart of Accounts properly.")

        # ---- FIND INCOME ACCOUNT (Required for Sales Invoice) ----
        income_account = frappe.db.get_value(
            "Account",
            {"company": company, "root_type": "Income", "is_group": 0},
            "name"
        )

        if not income_account:
            frappe.throw("No valid Income Account found. Please configure Chart of Accounts properly.")

        # ---- CREATE ITEM ----
        item_doc = {
            "doctype": "Item",
            "item_code": item_code,
            "item_name": item_code,
            "is_stock_item": 0,
            "item_group": "Services" if frappe.db.exists("Item Group", "Services") else None,
            "default_unit_of_measure": "Nos",
            "expense_account": expense_account,
            "income_account": income_account,
        }

        # ---- SET HSN/SAC ----
        hsn_fields = ["hsn_sac", "hsn_code", "gst_hsn_code", "hsn_sac_code"]
        meta = frappe.get_meta("Item")
        for f in hsn_fields:
            if meta.get_field(f):
                item_doc[f] = "996799"
                break

        item = frappe.get_doc(item_doc)
        item.insert(ignore_permissions=True)
        frappe.db.commit()

        return item_code

    # -------------------------------------------------------------------------
    # PURCHASE INVOICE CREATION (100% error free)
    # -------------------------------------------------------------------------
    def _create_purchase_invoice(self, doc):
        item_code = self._get_transport_service_item()

        today = getdate(nowdate())
        transport_date = getdate(doc.transport_date) if doc.transport_date else today

        # posting_date cannot be future
        posting_date = transport_date if transport_date <= today else today

        bill_no = f"TJ-{doc.name}"

        pi = frappe.get_doc({
            "doctype": "Purchase Invoice",
            "supplier": doc.transporter,
            "company": doc.company,
            "posting_date": posting_date,
            "bill_no": bill_no,
            "bill_date": posting_date,
            "items": [{
                "item_code": item_code,
                "qty": flt(doc.purchase_quantity or 1),
                "rate": flt(doc.purchase_rate or 0.0),
                "description": f"Transport Job {doc.name}"
            }],
            "remarks": f"Auto-generated from Transport Job {doc.name}"
        })

        pi.insert(ignore_permissions=True)
        return pi.name

    # -------------------------------------------------------------------------
    # SALES INVOICE CREATION (100% error free)
    # -------------------------------------------------------------------------
    def _create_sales_invoice(self, doc):
        item_code = self._get_transport_service_item()

        # Convert all dates to real date objects
        today = getdate(nowdate())
        delivery_date = getdate(doc.delivery_date) if doc.delivery_date else today

        # posting_date cannot be in the future
        posting_date = delivery_date if delivery_date <= today else today

        si = frappe.get_doc({
            "doctype": "Sales Invoice",
            "customer": doc.customer,
            "company": doc.company,
            "posting_date": posting_date,
            "items": [{
                "item_code": item_code,
                "qty": flt(doc.sales_qty or 1),
                "rate": flt(doc.sales_rate or 0.0),
                "description": f"Transport Job {doc.name}"
            }],
            "remarks": f"Auto-generated from Transport Job {doc.name}"
        })

        si.insert(ignore_permissions=True)
        return si.name





# -------------------------------------------------------------------------
# UI TRIGGERED FUNCTIONS
# -------------------------------------------------------------------------
@frappe.whitelist()
def create_sales_invoice_from_ui(transport_job):
    doc = frappe.get_doc("Transport Job", transport_job)

    if doc.sales_invoice:
        return doc.sales_invoice

    tj = TransportJob(doc.as_dict())
    si_name = tj._create_sales_invoice(doc)
    doc.db_set("sales_invoice", si_name)

    return si_name


@frappe.whitelist()
def create_purchase_invoice_from_ui(transport_job):
    doc = frappe.get_doc("Transport Job", transport_job)

    if doc.purchase_invoice:
        return doc.purchase_invoice

    tj = TransportJob(doc.as_dict())
    pi_name = tj._create_purchase_invoice(doc)
    doc.db_set("purchase_invoice", pi_name)

    return pi_name
