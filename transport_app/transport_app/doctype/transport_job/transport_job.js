// Copyright (c) 2025, Parvez Khan Pathan and contributors
// For license information, please see license.txt

// frappe.ui.form.on("Transport Job", {
// 	refresh(frm) {

// 	},
// });

frappe.ui.form.on('Transport Job', {
    setup: function(frm) {
        // make profit read-only by script
        frm.set_df_property('profit_amount', 'read_only', 1);
    },
    purchase_rate: function(frm) { compute_profit(frm); },
    sales_rate: function(frm) { compute_profit(frm); },
    purchase_qty: function(frm) { compute_profit(frm); },
    sales_qty: function(frm) { compute_profit(frm); },
    transport_date: function(frm) {
        if (frm.doc.transport_date && (!frm.doc.status || frm.doc.status === 'Draft')) {
            frm.set_value('status', 'In Transit');
        }
    },
    purchase_rate: function(frm) { compute_amounts(frm); },
    purchase_qty: function(frm) { compute_amounts(frm); },
    sales_rate: function(frm) { compute_amounts(frm); },
    sales_qty: function(frm) { compute_amounts(frm); },
    delivery_date: function(frm) {
        if (frm.doc.delivery_date) {
            frm.set_value('status', 'Completed');
        }
    },
    measurement_type: function(frm) {
        if (!frm.doc.measurement_type) return;

        if (frm.doc.measurement_type === "Distance (km)") {
            frm.set_value("purchase_based_on_uom", "Kilometer");
            frm.set_value("sales_based_on_uom", "Kilometer");
        } 
        else if (frm.doc.measurement_type === "Weight (ton)") {
            frm.set_value("purchase_based_on_uom", "Tonne");
            frm.set_value("sales_based_on_uom", "Tonne");
        }
    },
    from_location: function(frm) {
        update_route(frm);
    },

    to_location: function(frm) {
        update_route(frm);
    },

    distance_km: function(frm) {
        if (frm.doc.measurement_type === "Distance (km)") {
            frm.set_value("purchase_quantity", frm.doc.distance_km || 0);
            frm.set_value("sales_qty", frm.doc.distance_km || 0);
        }
    },
    weight_ton: function(frm) {
        if (frm.doc.measurement_type === "Weight (ton)") {
            frm.set_value("purchase_quantity", frm.doc.weight_ton || 0);
            frm.set_value("sales_qty", frm.doc.weight_ton || 0);
        }
    },
    measurement_type: function(frm) {
        if (!frm.doc.measurement_type) return;

        if (frm.doc.measurement_type === "Distance (km)") {
            frm.set_value("purchase_based_on_uom", "Kilometer");
            frm.set_value("sales_based_on_uom", "Kilometer");

            // auto-calc quantities
            frm.set_value("purchase_quantity", frm.doc.distance_km || 0);
            frm.set_value("sales_qty", frm.doc.distance_km || 0);

            // show/hide fields
            frm.toggle_display("distance_km", true);
            frm.toggle_display("weight_ton", false);
        } 
        else if (frm.doc.measurement_type === "Weight (ton)") {
            frm.set_value("purchase_based_on_uom", "Tonne");
            frm.set_value("sales_based_on_uom", "Tonne");

            // auto-calc quantities
            frm.set_value("purchase_quantity", frm.doc.weight_ton || 0);
            frm.set_value("sales_qty", frm.doc.weight_ton || 0);

            // show/hide fields
            frm.toggle_display("distance_km", false);
            frm.toggle_display("weight_ton", true);
        }
    },

    refresh: function(frm) {
        frm.set_query("transporter", function() {
            return {
                filters: {
                    is_transporter: 1
                }
            };
        });

        // Auto-set default job_date for new entries
        if (frm.is_new() && !frm.doc.job_date) {
            frm.set_value("job_date", frappe.datetime.nowdate());
        }

        // ---- HIDE invoice fields initially ----
        frm.toggle_display("sales_invoice", false);
        frm.toggle_display("purchase_invoice", false);

        // ---- SHOW them only when invoice exists ----
        if (frm.doc.sales_invoice) {
            frm.toggle_display("sales_invoice", true);
        }
        if (frm.doc.purchase_invoice) {
            frm.toggle_display("purchase_invoice", true);
        }

        // auto-apply UOM on refresh
        if (frm.doc.measurement_type === "Distance (km)") {
            frm.set_value("purchase_based_on_uom", "Kilometer");
            frm.set_value("sales_based_on_uom", "Kilometer");
        }

        if (frm.doc.measurement_type === "Weight (ton)") {
            frm.set_value("purchase_based_on_uom", "Tonne");
            frm.set_value("sales_based_on_uom", "Tonne");
        }


        // --------------------------------------------------------------------
        // SALES INVOICE BUTTONS
        // --------------------------------------------------------------------
        if (frm.doc.docstatus === 1) {
            if (!frm.doc.sales_invoice) {
                // show create button
                frm.add_custom_button("Generate Sales Invoice", () => {
                    frappe.call({
                        method: 'transport_app.transport_app.doctype.transport_job.transport_job.create_sales_invoice_from_ui',
                        args: { transport_job: frm.doc.name },
                        freeze: true,
                        callback: function(r) {
                            if (!r.exc) {
                                frm.set_value('sales_invoice', r.message);
                                frm.refresh_field('sales_invoice');
                                // frm.save();
                                frappe.show_alert('Sales Invoice created: ' + r.message);
                                frm.reload_doc(); // Refresh form
                            }
                        }
                    });
                });
            } else {
                // show view button
                frm.add_custom_button(
                    `View Sales Invoice (${frm.doc.sales_invoice})`,
                    () => frappe.set_route("Form", "Sales Invoice", frm.doc.sales_invoice)
                );
            }
        }

        // --------------------------------------------------------------------
        // PURCHASE INVOICE BUTTONS
        // --------------------------------------------------------------------
        if (frm.doc.docstatus === 1) {
            if (!frm.doc.purchase_invoice) {
                // show create button
                frm.add_custom_button("Generate Purchase Invoice", () => {
                    frappe.call({
                        method: 'transport_app.transport_app.doctype.transport_job.transport_job.create_purchase_invoice_from_ui',
                        args: { transport_job: frm.doc.name },
                        freeze: true,
                        callback: function(r) {
                            if (!r.exc) {
                                frm.set_value('purchase_invoice', r.message);
                                frm.refresh_field('sales_invoice');
                                // frm.save();
                                frappe.show_alert('Purchase Invoice created: ' + r.message);
                                frm.reload_doc(); // Refresh form
                            }
                        }
                    });
                });
            } else {
                // show view button
                frm.add_custom_button(
                    `View Purchase Invoice (${frm.doc.purchase_invoice})`,
                    () => frappe.set_route("Form", "Purchase Invoice", frm.doc.purchase_invoice)
                );
            }
        }

    }
});

function compute_profit(frm) {
    const sales_total = (frm.doc.sales_rate || 0) * (frm.doc.sales_qty || 1);
    const purchase_total = (frm.doc.purchase_rate || 0) * (frm.doc.purchase_quantity || 1);
    const profit = flt(sales_total - purchase_total, 2);
    frm.set_value('profit_amount', profit);
}

function update_route(frm) {
    if (frm.doc.from_location && frm.doc.to_location) {
        // Professional logistics format
        frm.set_value("route", `${frm.doc.from_location} → ${frm.doc.to_location}`);
    }
}

function compute_amounts(frm) {
    // Calculate Sales Amount
    const sales_amount = (frm.doc.sales_rate || 0) * (frm.doc.sales_qty || 0);
    frm.set_value("sales_amount", sales_amount);

    // Calculate Purchase Amount
    const purchase_amount = (frm.doc.purchase_rate || 0) * (frm.doc.purchase_quantity || frm.doc.purchase_qty || 0);
    frm.set_value("purchase_amount", purchase_amount);
}