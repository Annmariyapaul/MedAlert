/**
 * API Configuration
 * 
 * Dynamically determines the API base URL based on the current environment:
 * - Development (localhost): http://127.0.0.1:5000
 * - Production (deployed): Uses the same domain and port as the frontend
 * 
 * Usage:
 *   fetch(`${API_URL}/endpoint/path`, { ... })
 *   fetch(`${API_URL}/login`, { ... })
 */

// Detect API URL based on current domain
const API_URL = (() => {
    const hostname = window.location.hostname;
    const port = window.location.port;
    
    // Development: localhost/127.0.0.1
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
        return 'http://127.0.0.1:5000';
    }
    
    // Production: use same domain and port as frontend
    // (Flask backend runs on same host as frontend when deployed)
    const protocol = window.location.protocol; // http: or https:
    const host = port ? `${hostname}:${port}` : hostname;
    return `${protocol}//${host}`;
})();

console.log(`📡 API Base URL: ${API_URL}`);
