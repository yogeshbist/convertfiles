-- One row per (day, metric, key). Nothing else is ever stored: no IPs, no file
-- names, no file contents, no user identifiers.
CREATE TABLE IF NOT EXISTS daily (
  day    TEXT    NOT NULL,              -- YYYY-MM-DD (UTC)
  metric TEXT    NOT NULL,              -- views | uniq | conv | fail | pair | page | device | ref | failpair
  key    TEXT    NOT NULL DEFAULT '',   -- e.g. 'heic>jpg' for pair, '/mov-to-mp4/' for page
  n      INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (day, metric, key)
);
CREATE INDEX IF NOT EXISTS daily_metric_day ON daily (metric, day);

-- Ratings and comments people leave. Shown on the site (hidden = 0). The only
-- per-visitor value is iph, a salted daily hash used for a submissions-per-day
-- limit; it cannot be turned back into an address and is meaningless after the day.
CREATE TABLE IF NOT EXISTS feedback (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  ts     INTEGER NOT NULL,              -- unix ms
  stars  INTEGER NOT NULL,              -- 1..5
  text   TEXT    NOT NULL DEFAULT '',
  name   TEXT    NOT NULL DEFAULT '',
  page   TEXT    NOT NULL DEFAULT '',   -- where it was left, e.g. /compress-image/
  hidden INTEGER NOT NULL DEFAULT 0,
  iph    TEXT    NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS feedback_ts ON feedback (ts);

-- Web Push subscriptions (bell on the site). One row per browser endpoint;
-- topics is a JSON object {new, lastdate, results} of booleans. Dead
-- endpoints (404/410 from the push service) are deleted by /push/send.
CREATE TABLE IF NOT EXISTS push_subs (
  endpoint TEXT PRIMARY KEY,
  p256dh   TEXT NOT NULL,
  auth     TEXT NOT NULL,
  topics   TEXT NOT NULL DEFAULT '{}',
  ua       TEXT NOT NULL DEFAULT '',
  updated  INTEGER NOT NULL DEFAULT 0
);
