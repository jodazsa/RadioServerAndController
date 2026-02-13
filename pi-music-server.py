#!/usr/bin/env python3
"""
Simple backend server to send SSH commands to Raspberry Pi
Run this on your computer, then open the HTML file in your browser
"""

from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import subprocess
import re

# Configuration - Update these!
PI_USER = "radio"  # Your Raspberry Pi username
PI_HOST = "mothership.local"  # Your Pi's IP address (can be overridden from web interface)

# Security: Only allow these command patterns
ALLOWED_COMMANDS = [
    r'^mpc\s+(play|pause|stop|volume\s+\d+)$',
    r'^radio-play\s+\S+\s+\S+$',
]

# Common SSH options to use for all connections
SSH_OPTIONS = [
    '-o', 'BatchMode=yes',
    '-o', 'ConnectTimeout=5',
    '-o', 'StrictHostKeyChecking=accept-new'
]

def is_command_allowed(command):
    """Check if command matches allowed patterns"""
    command = command.strip()
    for pattern in ALLOWED_COMMANDS:
        if re.match(pattern, command):
            return True
    return False

class CommandHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        """Handle CORS preflight"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        """Handle GET requests"""
        if self.path == '/config':
            # Serve configuration to the frontend
            self.send_json_response(200, {
                'host': PI_HOST,
                'user': PI_USER
            })
        else:
            self.send_error(404)

    def do_POST(self):
        """Handle command POST requests"""
        if self.path == '/command':
            try:
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
            except (ValueError, json.JSONDecodeError) as e:
                self.send_json_response(400, {
                    'success': False,
                    'error': 'Invalid request format',
                    'error_type': 'invalid_request'
                })
                return
            
            host = data.get('host', PI_HOST)
            command = data.get('command', '')
            
            # Validate command against whitelist
            if not is_command_allowed(command):
                self.send_json_response(403, {
                    'success': False,
                    'error': f'Command not allowed: {command}',
                    'error_type': 'forbidden_command'
                })
                return
            
            try:
                # Execute SSH command
                result = subprocess.run(
                    ['ssh'] + SSH_OPTIONS + [f'{PI_USER}@{host}', command],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0:
                    response = {
                        'success': True,
                        'output': result.stdout.strip(),
                        'command': command
                    }
                else:
                    response = {
                        'success': False,
                        'error': result.stderr.strip() or 'Command failed',
                        'error_type': 'command_failed',
                        'exit_code': result.returncode
                    }
                
                self.send_json_response(200, response)
                
            except subprocess.TimeoutExpired:
                self.send_json_response(504, {
                    'success': False,
                    'error': 'SSH command timed out',
                    'error_type': 'timeout'
                })
            except FileNotFoundError:
                self.send_json_response(500, {
                    'success': False,
                    'error': 'SSH client not found. Is OpenSSH installed?',
                    'error_type': 'ssh_not_found'
                })
            except Exception as e:
                self.send_json_response(500, {
                    'success': False,
                    'error': str(e),
                    'error_type': 'unknown_error'
                })
        
        elif self.path == '/status':
            # Get current playing status
            try:
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
            except (ValueError, json.JSONDecodeError):
                self.send_json_response(400, {
                    'success': False,
                    'error': 'Invalid request format'
                })
                return
            
            host = data.get('host', PI_HOST)
            
            try:
                # Get current track info and status
                result = subprocess.run(
                    ['ssh'] + SSH_OPTIONS + [f'{PI_USER}@{host}', 'mpc current'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                current_track = result.stdout.strip() if result.returncode == 0 else ''
                
                # Get playback state
                status_result = subprocess.run(
                    ['ssh'] + SSH_OPTIONS + [f'{PI_USER}@{host}', 'mpc status'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                is_playing = '[playing]' in status_result.stdout
                is_paused = '[paused]' in status_result.stdout
                
                # Parse volume from status
                volume = 50  # default
                match = re.search(r'volume:\s*(\d+)%', status_result.stdout)
                if match:
                    volume = int(match.group(1))
                
                self.send_json_response(200, {
                    'success': True,
                    'current_track': current_track,
                    'is_playing': is_playing,
                    'is_paused': is_paused,
                    'volume': volume
                })
                
            except subprocess.TimeoutExpired:
                self.send_json_response(504, {
                    'success': False,
                    'error': 'Timeout getting status',
                    'error_type': 'timeout'
                })
            except Exception as e:
                self.send_json_response(500, {
                    'success': False,
                    'error': str(e),
                    'error_type': 'unknown_error'
                })
        
        elif self.path == '/state':
            # Get current radio state (bank/station)
            try:
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
            except (ValueError, json.JSONDecodeError):
                self.send_json_response(400, {'success': False, 'error': 'Invalid request'})
                return
            
            host = data.get('host', PI_HOST)
            
            try:
                result = subprocess.run(
                    ['ssh'] + SSH_OPTIONS + [f'{PI_USER}@{host}', 'cat /home/radio/.radio-state'],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                
                if result.returncode == 0:
                    # Parse the state file
                    state = {}
                    for line in result.stdout.strip().split('\n'):
                        if '=' in line:
                            key, value = line.split('=', 1)
                            state[key] = value
                    
                    self.send_json_response(200, {
                        'success': True,
                        'bank': int(state.get('current_bank', 0)),
                        'station': int(state.get('current_station', 0)),
                        'bank_name': state.get('bank_name', ''),
                        'station_name': state.get('station_name', ''),
                        'playback_state': state.get('playback_state', 'stopped')
                    })
                else:
                    self.send_json_response(200, {
                        'success': False,
                        'error': 'Could not read state file'
                    })
                    
            except subprocess.TimeoutExpired:
                self.send_json_response(504, {'success': False, 'error': 'Timeout', 'error_type': 'timeout'})
            except Exception as e:
                self.send_json_response(500, {'success': False, 'error': str(e)})
        
        else:
            self.send_error(404)
    
    def send_json_response(self, status_code, data):
        """Send JSON response with proper headers"""
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def log_message(self, format, *args):
        """Custom logging"""
        print(f"[{self.date_time_string()}] {format % args}")

def main():
    print("=" * 60)
    print("Pi Music Controller Backend Server")
    print("=" * 60)
    print(f"\nConfigured for: {PI_USER}@{PI_HOST}")
    print("\nAllowed commands:")
    for pattern in ALLOWED_COMMANDS:
        print(f"  - {pattern}")
    print("\nIMPORTANT: Make sure you have SSH key authentication set up!")
    print("Test with: ssh {}@{} 'mpc status'".format(PI_USER, PI_HOST))
    print("\nServer starting on http://localhost:8080")
    print("Open pi-music-controller.html in your browser.\n")
    print("Press Ctrl+C to stop the server\n")
    print("=" * 60)
    
    server = HTTPServer(('localhost', 8080), CommandHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n\nServer stopped.")
        server.shutdown()


if __name__ == '__main__':
    main()
