// sidebar.js — inject sidebar HTML into any page
// Usage: <div id="sidebar-root"></div>  
//        <script src="js/config.js"></script> (before sidebar.js)
//        <script src="js/sidebar.js"></script>

// Logout handler
async function logout() {
    try {
        // Clear session-specific flags
        sessionStorage.removeItem('lowStockShown');
        
        await fetch(`${API_URL}/logout`, {
            method: "POST",
            credentials: 'include'  // ✓ Send HTTP-only cookies with request
        });
        window.location.href = "login.html";
    } catch (e) {
        console.error("Logout error:", e);
        window.location.href = "login.html";
    }
}

// Mobile menu toggle
function toggleMobileMenu() {
    const sidebar = document.querySelector('.sidebar');
    const backdrop = document.querySelector('.sidebar-backdrop');
    const hamburger = document.querySelector('.hamburger');
    
    if (sidebar) sidebar.classList.toggle('active');
    if (backdrop) backdrop.classList.toggle('active');
    if (hamburger) hamburger.classList.toggle('active');
}

function closeMobileMenu() {
    const sidebar = document.querySelector('.sidebar');
    const backdrop = document.querySelector('.sidebar-backdrop');
    const hamburger = document.querySelector('.hamburger');
    
    if (sidebar) sidebar.classList.remove('active');
    if (backdrop) backdrop.classList.remove('active');
    if (hamburger) hamburger.classList.remove('active');
}

(function () {
    const currentPage = window.location.pathname.split("/").pop() || "dashboard.html";

    const links = [
        { href: "dashboard.html",      icon: "🏠", label: "Dashboard",    section: null },
        { href: "notifications.html",  icon: "🔔", label: "Notifications", section: null },
        { href: null,                  icon: null,  label: "MY HEALTH",     section: true },
        { href: "my-medicines.html",   icon: null , label: "My Medicines",   section: null },
        { href: null,                  icon: null,  label: "PATIENTS",      section: true },
        { href: "patients.html",       icon: "👥", label: "All Patients",   section: null },
        { href: null,                  icon: null,  label: "PATIENT CARE",   section: true },
        { href: "medicines.html",      icon: "💊", label: "Medicines",      section: null },
        { href: "reminders.html",      icon: "⏰", label: "Reminders",      section: null },
        { href: null,                  icon: null,  label: "REPORTS",       section: true },
        { href: "reports.html",        icon: "📊", label: "Analytics",      section: null },
    ];

    let nav = "";
    links.forEach(l => {
        if (l.section) {
            nav += `<div class="nav-section">${l.label}</div>`;
        } else {
            const active = currentPage === l.href ? "active" : "";
            const iconDisplay = l.icon ? `${l.icon} ` : "";
            nav += `<a href="${l.href}" class="nav-item ${active}" onclick="closeMobileMenu()">${iconDisplay}${l.label}</a>`;
        }
    });

    const html = `
    <aside class="sidebar">
        <div class="logo">💊 MedAlert</div>
        ${nav}
        <div class="sidebar-bottom">
            <a href="#" class="nav-item" onclick="logout(); return false;">
                🚪 Logout
            </a>
        </div>
    </aside>
    
    <div class="sidebar-backdrop" onclick="closeMobileMenu()"></div>
    
    <div class="hamburger" onclick="toggleMobileMenu()">
        <span></span>
        <span></span>
        <span></span>
    </div>`;

    const root = document.getElementById("sidebar-root");
    if (root) root.outerHTML = html;
})();