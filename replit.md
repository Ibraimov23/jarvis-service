# JARVIS CONTROL - Smart Access Control System

## Overview

JARVIS CONTROL is an intelligent Flask-based access control system designed for Jarvis company that seamlessly integrates with Bitrix24 for automated employee time tracking. The system receives real-time access control events (entry/exit), intelligently processes employee data, and communicates with Bitrix24 API to manage work schedules, lunch breaks, and comprehensive attendance tracking. It features a modern web dashboard with live terminal monitoring for real-time system status and event visualization.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Web Framework
- **Flask Application**: Core web server handling HTTP requests and responses
- **Template Engine**: Jinja2 templates for rendering HTML pages with Bootstrap dark theme
- **Static Assets**: CSS styling with custom themes and responsive design
- **Proxy Handling**: ProxyFix middleware for proper header handling in deployment environments

### Data Processing
- **XML/JSON Parsing**: Handles incoming access control events in multiple formats using xmltodict
- **Employee Tracking**: In-memory storage for active employee sessions with cleanup mechanisms
- **Event Logging**: Global event log storage for system monitoring and debugging
- **Date/Time Handling**: Timezone-aware processing using pytz (Asia/Bishkek timezone)

### Business Logic
- **Access Control Events**: Processes entry/exit events with employee validation
- **Work Session Management**: Tracks work start, lunch breaks, and end times
- **Employee Validation**: Verifies employee IDs and prevents duplicate entries
- **Break Detection**: Automatically detects and handles lunch break periods

### Frontend Architecture
- **Dashboard Interface**: Main status page showing system metrics and recent activity
- **Logs Interface**: Detailed event logging with filtering and refresh capabilities
- **Responsive Design**: Bootstrap-based UI with dark theme and Feather icons
- **Real-time Updates**: JavaScript functionality for log refreshing and filtering

### API Design
- **RESTful Endpoints**: Status API for system health monitoring
- **Event Handling**: POST endpoint for receiving access control events
- **JSON Responses**: Structured API responses for status and metrics

## External Dependencies

### Bitrix24 Integration
- **API Endpoint**: Configurable Bitrix24 REST API URL for company integration
- **Dialog Communication**: Chat-based notifications through specific dialog channels
- **Work Time Tracking**: Automated work session management in Bitrix24 system

### Python Libraries
- **Flask**: Web framework for HTTP server and routing
- **Requests**: HTTP client library for Bitrix24 API communication
- **XMLtodict**: XML parsing for access control event data
- **Pytz**: Timezone handling for accurate time tracking
- **Python-dateutil**: Date/time parsing and manipulation
- **Werkzeug**: WSGI utilities and proxy handling

### Frontend Dependencies
- **Bootstrap**: UI framework with dark theme variant
- **Feather Icons**: Icon library for consistent visual elements
- **Custom CSS**: Additional styling for enhanced user experience

### Environment Configuration
- **BITRIX24_API**: External API endpoint configuration
- **DIALOG_ID**: Chat dialog identifier for notifications
- **SESSION_SECRET**: Flask session security configuration