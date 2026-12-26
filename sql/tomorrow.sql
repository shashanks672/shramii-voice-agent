SELECT t.name AS technician, s.slot || ':00' AS start_ist,
       s.visit_id, c.name AS customer, s.state
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v ON (v.service_day, v.id) = (s.service_day, s.visit_id)
JOIN customers c ON c.id = v.customer_id
WHERE s.service_day = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND s.state <> 'hold'
ORDER BY t.id, s.slot;
