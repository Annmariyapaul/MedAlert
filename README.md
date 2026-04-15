# MedAlert - Medicine Reminder & Management System

A comprehensive web-based application for managing medications, tracking adherence, and receiving timely reminders for medicine intake. MedAlert helps users (caregivers or healthcare providers) manage multiple patients' medication schedules with automated notifications and adherence tracking.

## Features

### Core Features
- **User Authentication**: Secure login system with bcrypt password hashing and session management
- **Multi-Patient Management**: Manage medications for multiple patients with role-based access control
- **Medicine Reminder System**: 
  - Frequency-based reminder generation (daily, weekly, custom intervals)
  - Time-specific reminders with ±1 minute notification window
  - Support for 20+ frequency options including custom patterns
- **Browser Notifications**: 
  - Pop-up notifications when medicine reminders are due
  - Sound alerts (toggleable)
  - Toast notifications as fallback
- **Adherence Tracking**:
  - Mark medicines as taken/not taken
  - Track missed doses
  - Generate adherence reports
- **Inventory Management**:
  - Track medicine stock levels
  - Low stock alerts
  - Medicine notes and special instructions
- **Personal Medications**: Separate "My Medicines" section for user's own medications
- **Notifications Dashboard**: Consolidated view of:
  - Low stock alerts
  - Missed doses
  - Medicines marked as taken
  - Sound preference settings

### User Interface
- Responsive dashboard with patient statistics
- Organized medicine forms with:
  - Comprehensive frequency dropdowns with optgroups
  - Dosage input with validation
  - Stock tracking
  - Notes section for special instructions
- Patient and medicine listing pages
- Real-time notification system


##  Screenshots

###  Login Page
![Login](medalert_login.png)

###  User Dashboard
![Dashboard](user_dashboard.png)

###  My Medicines
![Medicines](my_medicines_page.png)

###  Reminders
![Reminders](reminders.png)

###  Notifications
![Notifications](notifications.png)

###  Low Stock Alerts
![Low Stock](low_stock_alerts.png)

###  All Medicines
![All Medicines](all_medicines.png)

## Technology Stack

### Backend
- **Framework**: Flask 2.3.3
- **Database**: MySQL
- **ORM**: SQLAlchemy
- **Database Driver**: PyMySQL 1.1.0
- **Password Hashing**: bcrypt
- **Task Scheduling**: APScheduler
- **Testing**: pytest

### Frontend
- **HTML5/CSS3**: Semantic markup with responsive design
- **JavaScript**: Vanilla JS (no framework)
- **APIs**: 
  - Web Notifications API (browser notifications)
  - Web Audio API (sound playback)
  - Local Storage (preferences persistence)
- **Session Management**: HTTP-only cookies

### Database
- **MySQL 8.0+**
- **Schema**: Comprehensive relational design with:
  - Users (caregivers/providers)
  - Patients (under care)
  - Medicines (prescriptions)
  - Reminders (scheduled doses)
  - Notifications (system alerts)

## Project Structure

```
MedAlert/
├── backend/
│   ├── app.py                          # Flask application & API endpoints
│   ├── database.py                     # SQLAlchemy models & queries
│   ├── requirements.txt                # Python dependencies
│   ├── setup_db.py                     # Database initialization
│   ├── migrate_*.py                    # Database migration scripts
│   └── test/
│       ├── conftest.py                 # pytest configuration
│       └── test_api.py                 # 31 API endpoint tests
├── frontend/
│   ├── dashboard.html                  # Main dashboard page
│   ├── login.html                      # Authentication page
│   ├── medicines.html                  # Manage all medicines
│   ├── my-medicines.html               # User's personal medications
│   ├── patients.html                   # Patient management
│   ├── reminders.html                  # View upcoming reminders
│   ├── notifications.html              # View all notifications
│   ├── css/                            # Stylesheets
│   │   ├── theme.css                   # Global theme & variables
│   │   ├── sdashboard.css              # Dashboard styles
│   │   ├── slogin.css                  # Login page styles
│   │   ├── medicine.css                # Medicine forms/lists
│   │   ├── patient.css                 # Patient management styles
│   │   ├── reminder.css                # Reminder list styles
│   │   ├── notification.css            # Notification styles
│   │   └── report.css                  # Report generation styles
│   └── js/
│       ├── config.js                   # API configuration & endpoints
│       ├── sidebar.js                  # Navigation sidebar logic
│       ├── sound.js                    # Audio playback & preferences
│       ├── toast.js                    # Toast notification UI
│       └── utils.js                    # ReminderNotificationManager & helpers
├── Procfile                            # Heroku deployment config
├── database_schema.sql                 # Complete database schema
├── cleanup_duplicate_personal_patients.sql  # Data cleanup utility
└── [Documentation files]               # Various fix/deploy documentation
```

## Prerequisites

- **Python 3.8+**
- **MySQL 8.0+**
- **Modern web browser** (Chrome, Firefox, Safari, Edge)
- **Node.js/npm** (optional, for development tooling)

## Installation

### 1. Clone/Download the Repository
```bash
cd MedAlert
```

### 2. Set Up Python Virtual Environment
```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
cd backend
pip install -r requirements.txt
```

### 4. Configure Database

#### Option A: Create from Schema
```bash
# Open MySQL client and run:
mysql -u root -p < ../database_schema.sql
```

#### Option B: Use Setup Script
```bash
python setup_db.py
```

Update database credentials in [backend/database.py](backend/database.py):
```python
DATABASE_URL = 'mysql+pymysql://username:password@localhost/medalert'
```

### 5. Run Database Migrations (if upgrading)
```bash
python migrate_sessions.py
python migrate_personal_patients.py
python migrate_add_notes_column.py
python migrate_pattern_info.py
```

### 6. Start the Flask Backend
```bash
python app.py
```

The API will be available at `http://localhost:5000`

### 7. Access the Frontend
Open your web browser and navigate to:
```
http://localhost:5000
```

## Configuration

### Backend Configuration ([app.py](backend/app.py))
- `SECRET_KEY`: Set a strong secret for session management
- `PERMANENT_SESSION_LIFETIME`: Session timeout (default: 1 day)
- `DATABASE_URL`: MySQL connection string
- `SCHEDULER_ENABLED`: Enable/disable APScheduler for automated tasks

### Frontend Configuration ([js/config.js](frontend/js/config.js))
```javascript
const API_URL = 'http://localhost:5000';  // Backend API endpoint
```

### Sound Preferences
Sound settings are stored in browser Local Storage and persist across sessions. Toggle via the 🔔 button on the notifications page.

## API Endpoints

### Authentication
- `POST /login` - User login
- `POST /logout` - User logout
- `POST /register` - User registration

### Dashboard
- `GET /dashboard-data` - User's dashboard statistics
- `GET /medicines/low-stock` - Low stock medicine alerts

### Medicines
- `GET /medicines` - List all patient medicines
- `POST /medicines` - Add new medicine
- `PUT /medicines/<id>` - Update medicine details
- `DELETE /medicines/<id>` - Delete medicine

### Patients
- `GET /patients` - List all patients
- `POST /patients` - Add new patient
- `DELETE /patients/<id>` - Remove patient

### Reminders
- `GET /reminders` - Get upcoming reminders
- `PUT /reminders/<id>` - Mark reminder as taken/not taken

### Notifications
- `GET /notifications` - Get all user notifications
- `DELETE /notifications/<id>` - Clear notification

## Usage Guide

### For Caregivers/Healthcare Providers

1. **Register & Login**
   - Create account with username and password
   - Log in with credentials

2. **Add Patients**
   - Click "Patients" → "Add Patient"
   - Enter patient name

3. **Add Medicines**
   - Select patient from dashboard or medicines page
   - Click "Add Medicine"
   - Fill in:
     - Drug name
     - Dosage unit and quantity
     - Frequency (20+ preset options available)
     - Reminder time
     - Stock quantity
     - Special notes (optional)

4. **Track Reminders**
   - View "Reminders" page for all upcoming doses
   - Mark as taken when patient takes medicine
   - Browser pop-ups will appear when reminders are due

5. **Monitor Adherence**
   - Check missed doses in "Notifications"
   - Review adherence reports (if available)

6. **Manage Stock**
   - Low stock alerts appear in notifications
   - Update stock when refilling medicines

### For Personal Medicine Users

1. **Access "My Medicines"**
   - Add your own medications separate from patient list

2. **Set Reminders**
   - Configure dosage schedule
   - Receive browser notifications

3. **Track Intake**
   - Mark medicines as taken in reminders view

## Frequency Options

The system supports 20+ frequency patterns organized by category:

**Daily**: Once daily, Twice daily, Thrice daily, Every 6 hours, Every 8 hours, Every 12 hours

**Interval**: Alternate days, Every 3 days, Every 7 days

**Weekly**: Monday through Sunday individual selections

**Custom**: For specific schedules

**Other**: As needed (PRN)

### How Reminders Are Generated
For "Twice daily" at 14:57:
- First reminder: 14:57
- Second reminder: 02:57 (next day)

For "Thrice daily" at 14:57:
- Reminders: 14:57, 22:57, 06:57 (calculated offsets)

## Testing

### Run All Backend Tests
```bash
cd backend
pytest test/test_api.py -v
```

**Current Status**: ✅ 31/31 tests passing
- User authentication & session management
- Dashboard data filtering by user
- Medicine CRUD operations
- Reminder generation with all frequency types
- Multi-user data isolation
- Notification generation and filtering

### Test Coverage
- API endpoints: Comprehensive
- User isolation: Verified (no cross-user data access)
- Data integrity: Validated

## Database Cleanup

### Remove Duplicate Personal Patient Records
```bash
mysql -u root -p medalert < cleanup_duplicate_personal_patients.sql
```

This script:
- Removes duplicate "[Personal] {username}" records
- Keeps the first (lowest ID) personal patient per user
- Preserves all actual patient data
- Includes verification query

## Notifications

### Browser Notifications
- **Trigger**: When reminder time matches current time (±1 minute window)
- **Content**: Medicine name, patient, dosage
- **Sound**: Plays if enabled (default: system sound)
- **Permission**: Requested on first load

### Notification Types
1. **Medicine Reminders** (pop-ups)
2. **Low Stock Alerts** (notifications page)
3. **Missed Dose Alerts** (notifications page)

### Managing Sound
- Toggle sound on notifications page using 🔔 button
- Preference persists in browser Local Storage
- Applies globally across all pages

## Troubleshooting

### Dashboard Not Loading
- Check browser console for errors (F12)
- Verify user session is active (`/login` status)
- Ensure backend is running (`http://localhost:5000`)

### Reminders Not Appearing
- Check medicine frequency and start time
- Verify browser notifications are enabled
- Open notifications page to manually check reminders list
- Review browser console for JavaScript errors

### No Notifications/Sound
- Click 🔔 on notifications page to enable sound
- Check browser sound settings
- Allow notification permissions when prompted
- Clear browser cache if pop-ups don't appear

### Low Stock Alerts Missing
- Verify stock quantity is below threshold (default: 4 units)
- Check medicine belongs to current user
- Navigate to notifications page to refresh

### Database Connection Errors
- Verify MySQL is running
- Check database credentials in [backend/database.py](backend/database.py)
- Ensure database and tables exist (run `setup_db.py`)

## Known Limitations & Future Improvements

### Security (Priority: High)
- [ ] CSRF token protection on all forms
- [ ] Rate limiting on API endpoints
- [ ] Input validation & sanitization improvements
- [ ] Email verification for registration

### Performance (Priority: High)
- [ ] Connection pooling for database
- [ ] Frontend pagination (API ready, UI pending)
- [ ] Caching strategy for static assets
- [ ] Query optimization for large datasets

### Features (Priority: Medium)
- [ ] Email/SMS reminders
- [ ] Medicine interaction checking
- [ ] Barcode scanning for medicines
- [ ] Export reports (PDF/Excel)
- [ ] Medicine images/documentation
- [ ] Family/team collaboration
- [ ] Mobile app version

### Testing (Priority: Medium)
- [ ] Frontend unit tests (0% coverage)
- [ ] Integration tests
- [ ] Performance benchmarks
- [ ] Browser compatibility matrix

### User Experience (Priority: Low)
- [ ] Dark mode theme
- [ ] Multiple language support
- [ ] Dashboard customization
- [ ] Accessibility improvements (WCAG)

## Deployment

### Heroku Deployment
```bash
# Prerequisites: Heroku CLI, ClearDB MySQL add-on

heroku create your-app-name
heroku addons:create cleardb:ignite
heroku config:set FLASK_ENV=production
git push heroku main
```

See [DEPLOY_CHECKLIST.md](DEPLOY_CHECKLIST.md) for full deployment guide.

### Environment Variables
Set in `.env` or Heroku config:
```
FLASK_ENV=production
DATABASE_URL=mysql+pymysql://user:pass@host/medalert
SECRET_KEY=your-secret-key
DEBUG=False
```

## Development Workflow

### Making Changes
1. Create feature branch: `git checkout -b feature/your-feature`
2. Make changes to backend or frontend
3. Run tests: `pytest test/test_api.py`
4. Commit: `git commit -am "Add feature description"`
5. Push: `git push origin feature/your-feature`

### Database Migrations
For schema changes:
1. Create migration file: `migrate_your_change.py`
2. Test: Run on development database
3. Document in comments
4. Execute in production with backup

## Documentation

- [DATABASE_SCHEMA.sql](database_schema.sql) - Complete ER diagram in comments
- [ADHERENCE_REPORT.md](ADHERENCE_REPORT.md) - Adherence tracking details
- [REMINDER_GENERATION_FIX_README.md](REMINDER_GENERATION_FIX_README.md) - Reminder logic
- [SESSION_FIX_README.md](SESSION_FIX_README.md) - Session management
- [TECHNICAL_DEBT_FIXES_SUMMARY.md](TECHNICAL_DEBT_FIXES_SUMMARY.md) - Improvements made

## Contributing

Contributions are welcome! Please:
1. Follow Python PEP 8 style guide
2. Write clear commit messages
3. Add tests for new features
4. Update documentation

## License

This project is provided as-is for educational and personal use.

## Support & Contact

For issues, questions, or suggestions:
1. Check existing documentation files
2. Review test cases for usage examples
3. Consult database schema for data model details

## Project Statistics

- **Backend Files**: 8 (app.py, database.py, setup, migrations, tests)
- **Frontend Pages**: 7 HTML files
- **CSS Modules**: 7 stylesheets
- **JavaScript**: 5 modules
- **API Endpoints**: 20+
- **Database Tables**: 8
- **Test Coverage**: 31 comprehensive API tests (100% passing)
- **Supported Frequencies**: 20+ medicine schedules
- **Languages**: Python, JavaScript, HTML/CSS, SQL

---

**Last Updated**: April 2026
**Version**: 1.0
**Status**: Production Ready ✅
