import sqlite3
  import json
  import os
  from datetime import datetime

  class Database:
      def __init__(self, db_path='Nexa-Exchange-andMm-Authority-2/data/database.db'):
          self.db_path = db_path
          self.init_db()

      def get_connection(self):
          conn = sqlite3.connect(self.db_path)
          conn.row_factory = sqlite3.Row
          return conn

      def init_db(self):
          with self.get_connection() as conn:
              conn.execute('CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT)')
              conn.execute('CREATE TABLE IF NOT EXISTS rates (category TEXT PRIMARY KEY, rate REAL)')
              conn.execute('CREATE TABLE IF NOT EXISTS limits (user_id INTEGER PRIMARY KEY, usd_limit REAL)')
              conn.execute('''CREATE TABLE IF NOT EXISTS tickets (
                  ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  channel_id INTEGER,
                  owner_id INTEGER,
                  claimer_id INTEGER,
                  category TEXT,
                  inr_amount REAL,
                  usd_amount REAL,
                  coin TEXT,
                  status TEXT DEFAULT 'open',
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
              )''')
              conn.execute('''CREATE TABLE IF NOT EXISTS deals (
                  deal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                  staff_id INTEGER,
                  client_id INTEGER,
                  usd_amount REAL,
                  category TEXT,
                  period TEXT,
                  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
              )''')
              conn.execute('CREATE TABLE IF NOT EXISTS upi (user_id INTEGER, slot INTEGER, upi_id TEXT, PRIMARY KEY (user_id, slot))')
              conn.execute('CREATE TABLE IF NOT EXISTS staff_profiles (user_id INTEGER PRIMARY KEY, join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
              conn.commit()

      def execute(self, query, params=()):
          with self.get_connection() as conn:
              cursor = conn.execute(query, params)
              conn.commit()
              return cursor

      def fetchone(self, query, params=()):
          with self.get_connection() as conn:
              row = conn.execute(query, params).fetchone()
              return dict(row) if row else None

      def fetchall(self, query, params=()):
          with self.get_connection() as conn:
              rows = conn.execute(query, params).fetchall()
              return [dict(row) for row in rows]
  