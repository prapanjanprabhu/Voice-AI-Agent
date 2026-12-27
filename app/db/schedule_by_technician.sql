-- Tomorrow's schedule, listed by technician.
SELECT t.name                             AS technician,
       ts.label                           AS time,
       c.name                             AS customer,
       COALESCE(v.appliance, w.appliance) AS appliance,
       COALESCE(v.address, w.address)     AS address,
       v.landmark,
       s.status,
       s.reason
FROM schedule s
JOIN technicians t       ON t.id = s.technician_id
JOIN time_slots ts       ON ts.code = s.slot
LEFT JOIN visits v       ON v.id = s.visit_id
LEFT JOIN waiting_list w ON w.id = s.waiting_id
JOIN customers c         ON c.id = COALESCE(v.customer_id, w.customer_id)
WHERE s.visit_date = %(visit_date)s
ORDER BY t.id, s.slot;
