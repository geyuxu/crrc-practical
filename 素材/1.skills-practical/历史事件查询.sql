SELECT * FROM events WHERE site=? AND asset=? AND point=? AND occurred_at>=? AND occurred_at<? ORDER BY occurred_at, event_id
