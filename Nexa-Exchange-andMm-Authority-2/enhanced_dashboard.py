from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_socketio import SocketIO, emit
import json
import os
from datetime import datetime, timedelta
from database import DatabaseManager
from admin_panel import AutoResponseManager, RoleManager

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
socketio = SocketIO(app, cors_allowed_origins="*")

# Initialize managers
db = DatabaseManager()
auto_mgr = AutoResponseManager()
role_mgr = RoleManager()

@app.route('/')
def dashboard():
    """Main dashboard page with enhanced statistics"""
    # Get comprehensive statistics
    stats = get_comprehensive_stats()
    return render_template('enhanced_dashboard.html', stats=stats)

@app.route('/admin')
def admin_panel():
    """Admin panel for bot configuration"""
    return render_template('admin_panel.html')

@app.route('/auto-responses')
def auto_responses():
    """Auto response management page"""
    responses = auto_mgr.auto_responses
    reactions = auto_mgr.auto_reactions
    return render_template('auto_responses.html', responses=responses, reactions=reactions)

@app.route('/role-management')
def role_management():
    """Role management page"""
    roles = role_mgr.role_config
    return render_template('role_management.html', roles=roles)

@app.route('/api/stats')
def api_stats():
    """API endpoint for real-time statistics"""
    return jsonify(get_comprehensive_stats())

@app.route('/api/tickets')
def api_tickets():
    """API endpoint for ticket data"""
    tickets = db.execute_query("SELECT * FROM tickets ORDER BY created_at DESC LIMIT 50")
    if isinstance(tickets, list):
        return jsonify([dict(ticket) for ticket in tickets])
    return jsonify([])

@app.route('/api/auto-responses', methods=['GET', 'POST', 'DELETE'])
def api_auto_responses():
    """API endpoint for auto response management"""
    if request.method == 'GET':
        return jsonify({
            'responses': auto_mgr.auto_responses,
            'reactions': auto_mgr.auto_reactions
        })
    
    elif request.method == 'POST':
        data = request.json
        if data.get('type') == 'response':
            auto_mgr.add_response(
                data['trigger'],
                data['response'],
                data.get('guild_id')
            )
        elif data.get('type') == 'reaction':
            auto_mgr.add_reaction(
                data['trigger'],
                data['reactions'],
                data.get('guild_id')
            )
        
        # Emit update to all connected clients
        socketio.emit('auto_response_update', {
            'responses': auto_mgr.auto_responses,
            'reactions': auto_mgr.auto_reactions
        })
        
        return jsonify({'success': True})
    
    elif request.method == 'DELETE':
        data = request.json
        trigger = data['trigger']
        guild_id = data.get('guild_id')
        
        if data.get('type') == 'response':
            auto_mgr.remove_response(trigger, guild_id)
        elif data.get('type') == 'reaction':
            auto_mgr.remove_reaction(trigger, guild_id)
        
        # Emit update to all connected clients
        socketio.emit('auto_response_update', {
            'responses': auto_mgr.auto_responses,
            'reactions': auto_mgr.auto_reactions
        })
        
        return jsonify({'success': True})

@app.route('/api/roles', methods=['GET', 'POST', 'DELETE'])
def api_roles():
    """API endpoint for role management"""
    if request.method == 'GET':
        return jsonify(role_mgr.role_config)
    
    elif request.method == 'POST':
        data = request.json
        role_mgr.add_role(
            data['role_type'],
            data['role_id'],
            data['guild_id']
        )
        
        # Emit update to all connected clients
        socketio.emit('role_update', role_mgr.role_config)
        
        return jsonify({'success': True})
    
    elif request.method == 'DELETE':
        data = request.json
        role_mgr.remove_role(
            data['role_type'],
            data['role_id'],
            data['guild_id']
        )
        
        # Emit update to all connected clients
        socketio.emit('role_update', role_mgr.role_config)
        
        return jsonify({'success': True})

@app.route('/api/ticket/<ticket_id>/close', methods=['POST'])
def api_close_ticket(ticket_id):
    """API endpoint to close a ticket"""
    try:
        # Close ticket in database
        db.execute_query(
            "UPDATE tickets SET status = 'closed', closed_at = ? WHERE ticket_id = ?",
            (datetime.now().isoformat(), ticket_id)
        )
        
        # Emit update to all connected clients
        socketio.emit('ticket_update', {'action': 'closed', 'ticket_id': ticket_id})
        
        return jsonify({'success': True, 'message': f'Ticket {ticket_id} closed successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/analytics')
def api_analytics():
    """API endpoint for advanced analytics"""
    analytics = get_advanced_analytics()
    return jsonify(analytics)

def get_comprehensive_stats():
    """Get comprehensive statistics for the dashboard"""
    try:
        # Basic ticket stats
        total_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets")
        open_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets WHERE status = 'open'")
        closed_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets WHERE status = 'closed'")
        claimed_tickets = db.execute_query("SELECT COUNT(*) as count FROM tickets WHERE claimed_by IS NOT NULL")
        
        # Response stats
        total_responses = len(auto_mgr.auto_responses)
        total_reactions = len(auto_mgr.auto_reactions)
        
        # Role stats
        total_roles = sum(len(roles) for roles in role_mgr.role_config.values())
        
        # Recent activity (last 24 hours)
        yesterday = (datetime.now() - timedelta(days=1)).isoformat()
        recent_tickets = db.execute_query(
            "SELECT COUNT(*) as count FROM tickets WHERE created_at > ?",
            (yesterday,)
        )
        
        # Category breakdown
        category_stats = db.execute_query(
            "SELECT category, COUNT(*) as count FROM tickets GROUP BY category"
        )
        
        return {
            'total_tickets': total_tickets[0]['count'] if total_tickets else 0,
            'open_tickets': open_tickets[0]['count'] if open_tickets else 0,
            'closed_tickets': closed_tickets[0]['count'] if closed_tickets else 0,
            'claimed_tickets': claimed_tickets[0]['count'] if claimed_tickets else 0,
            'total_responses': total_responses,
            'total_reactions': total_reactions,
            'total_roles': total_roles,
            'recent_tickets': recent_tickets[0]['count'] if recent_tickets else 0,
            'category_stats': [dict(cat) for cat in category_stats] if category_stats else [],
            'uptime': get_uptime(),
            'last_updated': datetime.now().isoformat()
        }
    except Exception as e:
        print(f"Error getting stats: {e}")
        return {
            'total_tickets': 0,
            'open_tickets': 0,
            'closed_tickets': 0,
            'claimed_tickets': 0,
            'total_responses': 0,
            'total_reactions': 0,
            'total_roles': 0,
            'recent_tickets': 0,
            'category_stats': [],
            'uptime': '0d 0h 0m',
            'last_updated': datetime.now().isoformat()
        }

def get_advanced_analytics():
    """Get advanced analytics data"""
    try:
        # Ticket resolution time
        resolution_times = db.execute_query("""
            SELECT 
                julianday(closed_at) - julianday(created_at) as resolution_days
            FROM tickets 
            WHERE closed_at IS NOT NULL
        """)
        
        avg_resolution = 0
        if resolution_times:
            times = [r['resolution_days'] for r in resolution_times if r['resolution_days']]
            avg_resolution = sum(times) / len(times) if times else 0
        
        # Most active users
        active_users = db.execute_query("""
            SELECT user_id, COUNT(*) as ticket_count
            FROM tickets
            GROUP BY user_id
            ORDER BY ticket_count DESC
            LIMIT 10
        """)
        
        # Hourly activity pattern
        hourly_activity = db.execute_query("""
            SELECT 
                strftime('%H', created_at) as hour,
                COUNT(*) as count
            FROM tickets
            GROUP BY hour
            ORDER BY hour
        """)
        
        # Daily activity (last 30 days)
        thirty_days_ago = (datetime.now() - timedelta(days=30)).isoformat()
        daily_activity = db.execute_query("""
            SELECT 
                DATE(created_at) as date,
                COUNT(*) as count
            FROM tickets
            WHERE created_at > ?
            GROUP BY date
            ORDER BY date
        """, (thirty_days_ago,))
        
        return {
            'avg_resolution_time': round(avg_resolution * 24, 2),  # Convert to hours
            'active_users': [dict(user) for user in active_users] if active_users else [],
            'hourly_activity': [dict(hour) for hour in hourly_activity] if hourly_activity else [],
            'daily_activity': [dict(day) for day in daily_activity] if daily_activity else []
        }
    except Exception as e:
        print(f"Error getting analytics: {e}")
        return {
            'avg_resolution_time': 0,
            'active_users': [],
            'hourly_activity': [],
            'daily_activity': []
        }

def get_uptime():
    """Calculate bot uptime"""
    # This is a simple implementation - you could store start time in a file
    try:
        with open('bot_start_time.txt', 'r') as f:
            start_time = datetime.fromisoformat(f.read().strip())
            uptime = datetime.now() - start_time
            
            days = uptime.days
            hours, remainder = divmod(uptime.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            
            return f"{days}d {hours}h {minutes}m"
    except:
        return "Unknown"

@socketio.on('connect')
def handle_connect():
    """Handle client connection"""
    emit('status', {'msg': 'Connected to ticket dashboard'})
    print('Client connected to dashboard')

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    print('Client disconnected from dashboard')

@socketio.on('request_stats')
def handle_stats_request():
    """Handle real-time stats request"""
    stats = get_comprehensive_stats()
    emit('stats_update', stats)

# Store bot start time when the dashboard starts
with open('bot_start_time.txt', 'w') as f:
    f.write(datetime.now().isoformat())

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)