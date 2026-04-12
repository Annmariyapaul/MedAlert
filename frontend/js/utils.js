/**
 * Frontend Utility Functions - Input Validation & Sanitization
 * Provides secure input handling and validation functions
 */

// ── Input Sanitization ──
/**
 * Escape HTML special characters to prevent XSS attacks
 * @param {string} text - Text to escape
 * @returns {string} Escaped text safe for HTML output
 */
function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

/**
 * Sanitize patient/medicine names for safe HTML rendering
 * @param {string} name - Name to sanitize
 * @returns {string} Sanitized name
 */
function sanitizeName(name) {
    return escapeHtml((name || '').trim());
}

// ── Phone Validation ──
/**
 * Validate Indian phone number format (10 digits)
 * @param {string} phone - Phone number to validate
 * @returns {boolean} True if valid
 */
function isValidPhone(phone) {
    if (!phone) return true; // Optional field
    const cleaned = phone.replace(/\D/g, '');
    return cleaned.length === 10 && /^[6-9]/.test(cleaned);
}

/**
 * Format phone number for display (e.g., "9876543210" -> "98765 43210")
 * @param {string} phone - Raw phone number
 * @returns {string} Formatted phone number
 */
function formatPhone(phone) {
    if (!phone) return '—';
    const cleaned = phone.replace(/\D/g, '');
    if (cleaned.length !== 10) return phone;
    return `${cleaned.slice(0, 5)} ${cleaned.slice(5)}`;
}

// ── Blood Group Validation ──
const VALID_BLOOD_GROUPS = ['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'];

/**
 * Validate blood group value
 * @param {string} bloodGroup - Blood group to validate
 * @returns {boolean} True if valid or empty
 */
function isValidBloodGroup(bloodGroup) {
    if (!bloodGroup) return true; // Optional field
    return VALID_BLOOD_GROUPS.includes(bloodGroup.toUpperCase());
}

// ── Dosage Validation ──
/**
 * Validate medicine dosage (non-empty, reasonable length)
 * @param {string} dosage - Dosage to validate
 * @returns {boolean} True if valid
 */
function isValidDosage(dosage) {
    if (!dosage) return false; // Required
    return dosage.trim().length > 0 && dosage.length <= 100;
}

// ── Age Validation ──
/**
 * Validate patient age (reasonable range)
 * @param {number} age - Age to validate
 * @returns {boolean} True if valid
 */
function isValidAge(age) {
    const ageNum = parseInt(age);
    return !isNaN(ageNum) && ageNum > 0 && ageNum <= 150;
}

// ── Time Format Validation ──
/**
 * Validate time format (HH:MM in 24-hour format)
 * @param {string} time - Time string (e.g., "14:30")
 * @returns {boolean} True if valid
 */
function isValidTime(time) {
    if (!time) return false;
    const regex = /^([0-1]\d|2[0-3]):([0-5]\d)$/;
    return regex.test(time);
}

// ── Stock Validation ──
/**
 * Validate medicine stock (non-negative integer)
 * @param {number} stock - Stock quantity
 * @returns {boolean} True if valid
 */
function isValidStock(stock) {
    const stockNum = parseInt(stock);
    return !isNaN(stockNum) && stockNum >= 0;
}

/**
 * Session validity check - verify user is still authenticated
 * Runs periodically to catch expired sessions
 */
let sessionCheckInterval = null;

function startSessionCheck(intervalMs = 60000) {
    // Check every minute (60,000ms) by default
    if (sessionCheckInterval) clearInterval(sessionCheckInterval);
    
    sessionCheckInterval = setInterval(async () => {
        try {
            const res = await fetch(`${API_URL}/auth-check`, {
                method: "GET",
                credentials: 'include'
            });
            if (!res.ok) {
                console.warn("Session expired, redirecting to login");
                showToast("Your session has expired. Please login again.", "warning");
                setTimeout(() => redirectToLogin(), 2000);
            }
        } catch (e) {
            console.log("Could not verify session, retrying later");
        }
    }, intervalMs);
}

function stopSessionCheck() {
    if (sessionCheckInterval) {
        clearInterval(sessionCheckInterval);
        sessionCheckInterval = null;
    }
}

// ── Form State Management ──
/**
 * Disable button with loading state
 * @param {HTMLElement} button - Button to disable
 * @param {string} loadingText - Text to show while loading (default: "Loading...")
 */
function setButtonLoading(button, loadingText = 'Loading...') {
    if (!button) return;
    button.dataset.originalText = button.textContent;
    button.textContent = loadingText;
    button.disabled = true;
}

/**
 * Restore button to original state
 * @param {HTMLElement} button - Button to restore
 */
function unsetButtonLoading(button) {
    if (!button) return;
    button.textContent = button.dataset.originalText || 'Save';
    button.disabled = false;
}

// ── Confirmation Dialogs ──
/**
 * Show delete confirmation with better UX than default confirm()
 * @param {string} itemType - Type of item (e.g., "patient", "medicine")
 * @param {string} itemName - Name of item to delete
 * @returns {boolean} True if user confirmed deletion
 */
function confirmDelete(itemType, itemName) {
    return confirm(`Are you sure you want to delete "${itemName}"?\n\nThis action cannot be undone.`);
}

// ── Data Formatting ──
/**
 * Format date for display (e.g., "April 12, 2026")
 * @param {Date|string} date - Date to format
 * @returns {string} Formatted date string
 */
function formatDate(date) {
    if (!date) return '—';
    const d = new Date(date);
    return d.toLocaleDateString('en-IN', { 
        year: 'numeric', 
        month: 'long', 
        day: 'numeric' 
    });
}

/**
 * Convert 24-hour time to 12-hour format with AM/PM
 * @param {string} time - Time in HH:MM format
 * @returns {string} Formatted time (e.g., "2:30 PM")
 */
function to12HourFormat(time) {
    if (!time) return '—';
    const [hours, minutes] = time.split(':');
    const hour = parseInt(hours);
    const ampm = hour >= 12 ? 'PM' : 'AM';
    const displayHour = hour > 12 ? hour - 12 : (hour === 0 ? 12 : hour);
    return `${displayHour}:${minutes} ${ampm}`;
}

// ── Browser Notification System ──
/**
 * Request browser notification permission and show reminder notifications
 */
class ReminderNotificationManager {
    constructor() {
        this.notifiedReminders = new Set(); // Track which reminders we've already notified
        this.requestPermission();
    }

    requestPermission() {
        if ('Notification' in window && Notification.permission === 'default') {
            Notification.requestPermission();
        }
    }

    /**
     * Check reminders and show notification for due ones
     * @param {Array} reminders - Array of reminder objects
     */
    checkAndNotify(reminders) {
        try {
            if (!('Notification' in window) || Notification.permission !== 'granted') {
                return; // Notifications not supported or not permitted
            }

            const now = new Date();
            const currentTime = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
            
            (reminders || []).forEach(reminder => {
                try {
                    const key = `${reminder.reminder_id}-${reminder.time}`;
                    
                    // Check if reminder time matches current time (within 1 minute window)
                    if (this.isTimeNow(reminder.time, currentTime) && !this.notifiedReminders.has(key) && !reminder.is_taken) {
                        this.notifiedReminders.add(key);
                        this.showNotification(reminder);
                    }
                } catch (e) {
                    console.warn("Error checking single reminder:", e);
                }
            });
        } catch (e) {
            console.warn("Error in checkAndNotify:", e);
        }
    }

    /**
     * Check if reminder time is now (within 1 minute window)
     * @param {string} reminderTime - Time in HH:MM format
     * @param {string} currentTime - Current time in HH:MM format
     * @returns {boolean}
     */
    isTimeNow(reminderTime, currentTime) {
        const [rh, rm] = reminderTime.split(':').map(Number);
        const [ch, cm] = currentTime.split(':').map(Number);
        
        const reminderMinutes = rh * 60 + rm;
        const currentMinutes = ch * 60 + cm;
        
        // Show notification if within 1 minute before or after scheduled time
        return Math.abs(reminderMinutes - currentMinutes) <= 1;
    }

    /**
     * Display browser notification for reminder
     * @param {Object} reminder - Reminder object
     */
    showNotification(reminder) {
        try {
            const title = '💊 Medicine Reminder';
            const options = {
                body: `Take ${sanitizeName(reminder.medicine_name)} (${sanitizeName(reminder.patient_name)})\n${reminder.dosage}`,
                icon: '🔔',
                badge: '💊',
                tag: `reminder-${reminder.reminder_id}`,
                requireInteraction: true, // Keep notification visible until user interacts
                actions: [
                    { action: 'mark-taken', title: 'Mark Taken ✓' },
                    { action: 'dismiss', title: 'Dismiss' }
                ]
            };

            const notification = new Notification(title, options);

            // Handle notification click
            notification.onclick = () => {
                window.focus();
                notification.close();
            };

            // Play sound if enabled
            if (typeof soundManager !== 'undefined') {
                soundManager.playNotification();
            }

            // Show toast alert (if toast.js is loaded)
            if (typeof showToast !== 'undefined') {
                showToast(`Reminder: ${reminder.medicine_name} for ${reminder.patient_name}`, 'info');
            }
        } catch (e) {
            console.warn("Error showing notification:", e);
        }
    }
}

// Initialize reminder notification manager (with error handling)
let reminderNotificationManager;
try {
    reminderNotificationManager = new ReminderNotificationManager();
} catch (e) {
    console.warn("Failed to initialize reminder notifications:", e);
}
