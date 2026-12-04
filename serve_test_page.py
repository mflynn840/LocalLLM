#!/usr/bin/env python3
import http.server
import socketserver
import os

# Change to the directory where the HTML file is located
os.chdir('/home/michael/AI/LocalLLM')

# Define the port
PORT = 35910

Handler = http.server.SimpleHTTPRequestHandler
with socketserver.TCPServer(("", PORT), Handler) as httpd:
    print(f"Serving at port {PORT}")
    httpd.serve_forever()