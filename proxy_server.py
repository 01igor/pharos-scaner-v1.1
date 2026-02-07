#!/usr/bin/env python3
"""
Optimized CORS proxy server for Pharos Hub API with proxy rotation
"""
from http.server import HTTPServer, BaseHTTPRequestHandler
import urllib.request
import urllib.error
import json
import random
import os
import time
import traceback

# Function to generate realistic browser headers (matching real browser request)
def get_browser_headers():
    chrome_version = '139.0.0.0'  # Use exact version from real request
    user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36'
    
    # Generate random Google Analytics cookies (format: _ga=GA1.1.XXXXXXXXX.YYYYYYYYYY)
    import random
    ga_id1 = random.randint(100000000, 999999999)
    ga_id2 = random.randint(1000000000, 9999999999)
    ga_session = random.randint(1000000000, 9999999999)
    ga_timestamp = int(time.time())
    cookie = f'_ga=GA1.1.{ga_id1}.{ga_id2}; _ga_9R37J7CL3J=GS2.1.s{ga_session}$o1$g1$t{ga_timestamp}$j46$l0$h0'
    
    return {
        'Content-Type': 'application/json',
        'User-Agent': user_agent,
        'Accept': '*/*',  # Real browser uses */*
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept-Encoding': 'gzip, deflate, br, zstd',
        'Origin': 'https://pharoshub.xyz',
        'Referer': 'https://pharoshub.xyz/',
        'Cookie': cookie,  # IMPORTANT: Add cookies!
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Sec-Ch-Ua': '"Not;A=Brand";v="99", "Google Chrome";v="139", "Chromium";v="139"',  # Fixed format
        'Sec-Ch-Ua-Mobile': '?0',
        'Sec-Ch-Ua-Platform': '"Windows"',
        'Priority': 'u=1, i',
        'Connection': 'keep-alive'
    }

# Load proxies from proxy.txt
def load_proxies():
    proxies = []
    proxy_file = 'proxy.txt'
    if os.path.exists(proxy_file):
        try:
            with open(proxy_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and ':' in line:
                        parts = line.split(':')
                        if len(parts) >= 4:
                            ip, port, username, password = parts[0], parts[1], parts[2], parts[3]
                            proxies.append({
                                'ip': ip,
                                'port': port,
                                'username': username,
                                'password': password,
                                'url': f'http://{username}:{password}@{ip}:{port}'
                            })
            print(f"Loaded {len(proxies)} proxies from {proxy_file}")
        except Exception as e:
            print(f"Error loading proxies: {e}")
    else:
        print(f"Warning: {proxy_file} not found, using direct connection")
    return proxies

PROXIES = load_proxies()

class ProxyHandler(BaseHTTPRequestHandler):
    def send_cors_headers(self):
        """Send CORS headers"""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Type', 'application/json; charset=utf-8')
    
    def send_json_response(self, data, status=200):
        """Send JSON response to client"""
        self.send_response(status)
        self.send_cors_headers()
        self.end_headers()
        json_response = json.dumps(data, ensure_ascii=False)
        self.wfile.write(json_response.encode('utf-8'))
    
    def create_proxy_opener(self, proxy):
        """Create urllib opener with proxy"""
        proxy_handler = urllib.request.ProxyHandler({
            'http': proxy['url'],
            'https': proxy['url']
        })
        return urllib.request.build_opener(proxy_handler)
    
    def parse_and_validate_json(self, result_bytes):
        """Parse and validate JSON from response bytes, try to extract if invalid"""
        try:
            result_text = result_bytes.decode('utf-8')
            return json.loads(result_text), result_text
        except (json.JSONDecodeError, UnicodeDecodeError):
            # Try to extract JSON from response
            result_text = result_bytes.decode('utf-8', errors='ignore')
            start_idx = result_text.find('{')
            end_idx = result_text.rfind('}') + 1
            if start_idx >= 0 and end_idx > start_idx:
                try:
                    json_str = result_text[start_idx:end_idx]
                    return json.loads(json_str), result_text
                except:
                    pass
            raise ValueError(f"Invalid JSON in response: {result_text[:200]}")
    
    def try_proxy_request(self, proxy, api_url, payload):
        """Try to make request through a single proxy, return JSON data or None"""
        try:
            opener = self.create_proxy_opener(proxy)
            
            req = urllib.request.Request(
                api_url,
                data=json.dumps(payload).encode('utf-8'),
                headers=get_browser_headers()
            )
            
            with opener.open(req, timeout=25) as response:
                result = response.read()
                status_code = response.getcode()
                
                if status_code >= 400:
                    # Try to read error message
                    try:
                        error_text = result.decode('utf-8', errors='ignore')
                        print(f"[ERROR] Error via proxy {proxy['ip']}: Status {status_code}")
                        if status_code == 403:
                            print(f"  403 Forbidden - may be blocked")
                        elif status_code == 429:
                            print(f"  429 Too Many Requests - rate limited")
                    except:
                        pass
                    time.sleep(0.3)
                    return None
                
                try:
                    parsed_json, result_text = self.parse_and_validate_json(result)
                    print(f"[SUCCESS] Success via proxy {proxy['ip']}: Status {status_code}, Response: {len(result_text)} bytes")
                    # Log first 100 chars of response for debugging
                    if parsed_json.get('success'):
                        print(f"  Response: success=True, total_points={parsed_json.get('total_points', 'N/A')}")
                    return parsed_json
                except (json.JSONDecodeError, ValueError) as e:
                    print(f"[ERROR] Invalid JSON from proxy {proxy['ip']}: {str(e)[:100]}")
                    time.sleep(0.2)
                    return None
        except urllib.error.HTTPError as http_error:
            print(f"[ERROR] HTTP Error via proxy {proxy['ip']}: {http_error.code} - {http_error.reason}")
            time.sleep(0.3)
            return None
        except urllib.error.URLError as url_error:
            print(f"[ERROR] URL Error via proxy {proxy['ip']}: {str(url_error)[:100]}")
            time.sleep(0.3)
            return None
        except Exception as proxy_error:
            error_msg = str(proxy_error)
            print(f"[ERROR] Proxy {proxy['ip']} failed: {error_msg[:100]}")
            time.sleep(0.3)
            return None
    
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors_headers()
        self.end_headers()
    
    def do_POST(self):
        if self.path != '/proxy':
            self.send_response(404)
            self.end_headers()
            return
        
        try:
            # Parse request
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length)
            data = json.loads(post_data.decode('utf-8'))
            api_url = data.get('url', 'https://pharoshub.xyz/assets/api/check-wallet')
            payload = data.get('body', {})
            
            print(f"Proxying request to: {api_url}")
            print(f"Payload: {payload}")
            
            # Try proxies
            if PROXIES:
                proxy_list = PROXIES.copy()
                random.shuffle(proxy_list)
                
                # Try only 5-10 proxies (as requested)
                max_proxies_to_try = min(10, len(proxy_list))
                print(f"Trying {max_proxies_to_try} proxies...")
                
                for i, proxy in enumerate(proxy_list[:max_proxies_to_try], 1):
                    print(f"[{i}/{max_proxies_to_try}] Trying proxy: {proxy['ip']}:{proxy['port']}")
                    result = self.try_proxy_request(proxy, api_url, payload)
                    if result is not None:
                        self.send_json_response(result)
                        return
                
                # All proxies failed
                print(f"ERROR: All {max_proxies_to_try} proxies failed!")
                self.send_json_response({
                    'error': 'All proxies failed',
                    'message': f'All {max_proxies_to_try} proxies failed. Please check proxy.txt file.',
                    'success': False
                })
            else:
                # No proxies available
                print("ERROR: No proxies available!")
                self.send_json_response({
                    'error': 'No proxies available',
                    'message': 'No proxies loaded from proxy.txt',
                    'success': False
                })
        
        except urllib.error.HTTPError as e:
            try:
                error_body = e.read().decode('utf-8')
                print(f"HTTP Error {e.code}: {error_body}")
                try:
                    error_json = json.loads(error_body)
                    self.send_json_response(error_json)
                except:
                    self.send_json_response({
                        'code': e.code,
                        'message': error_body if error_body else 'HTTP Error',
                        'success': False
                    })
            except:
                self.send_json_response({
                    'code': e.code,
                    'message': f'HTTP {e.code} Error',
                    'success': False
                })
        
        except Exception as e:
            error_msg = str(e)
            print(f"Error: {error_msg}")
            traceback.print_exc()
            self.send_json_response({
                'error': error_msg,
                'success': False,
                'message': error_msg
            })
    
    def log_message(self, format, *args):
        print(f"[{self.address_string()}] {format % args}")

if __name__ == '__main__':
    port = 8080
    server = None
    while port < 8090:
        try:
            server = HTTPServer(('localhost', port), ProxyHandler)
            print(f"CORS Proxy Server running on http://localhost:{port}")
            print("Press Ctrl+C to stop")
            server.serve_forever()
            break
        except OSError:
            port += 1
            if port >= 8090:
                print("Could not find available port")
                break
    if server:
        try:
            server.shutdown()
        except:
            pass
