#!/usr/bin/env python3
"""
Gunicorn configuration for BLAST-IT application
"""

import multiprocessing
import os

# Server socket
bind = "127.0.0.1:5001"
backlog = 2048

# Worker processes
workers = 1
worker_class = "sync"
worker_connections = 1000
timeout = 30
keepalive = 2

# Restart workers after this many requests, to help prevent memory leaks
max_requests = 1000
max_requests_jitter = 50

# Logging
accesslog = "/opt/lampp/htdocs/pgdd/logs/blast_it_access.log"
errorlog = "/opt/lampp/htdocs/pgdd/logs/blast_it_error.log"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s"'

# Process naming
proc_name = 'blast_it_gunicorn'

# Server mechanics
daemon = False
user = None
group = None
tmp_upload_dir = None

# SSL (if needed)
keyfile = None
certfile = None

# Application
wsgi_module = "app:app"
pythonpath = "/opt/lampp/htdocs/pgdd/blast-it"

# Development settings
reload = False
preload_app = True
