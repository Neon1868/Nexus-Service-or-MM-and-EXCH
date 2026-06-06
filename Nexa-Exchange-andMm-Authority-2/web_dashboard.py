from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_socketio import SocketIO, emit
import json
from datetime import datetime
from database import DatabaseManager
from config import TICKET_CATEGORIES, EMBED_COLORS

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ticket-dashboard-secret'
socketio = SocketIO(app, cors_allowed_origins="*")

# Initialize database manager
db = DatabaseManager()

@app.route('/')
def dashboard():
    """Main dashboard page"""
    # Get ticket statistics
    all_tickets = db.execute_query("SELECT * FROM tickets ORDER BY created_at DESC")
    if not isinstance(all_tickets, list):
        all_tickets = []
    
    open_tickets = [t for t in all_tickets if t['status'] == 'open']
    closed_tickets = [t for t in all_tickets if t['status'] == 'closed']
    claimed_tickets = [t for t in all_tickets if t['claimed_by'] is not None and t['status'] == 'open']
    
    # Get panels
    panels = db.execute_query("SELECT * FROM panels ORDER BY created_at DESC")
    if not isinstance(panels, list):
        panels = []
    
    stats = {
        'total_tickets': len(all_tickets),
        'open_tickets': len(open_tickets),
        'closed_tickets': len(closed_tickets),
        'claimed_tickets': len(claimed_tickets),
        'total_panels': len(panels)
    }
    
    return render_template('dashboard.html', 
                         stats=stats, 
                         recent_tickets=all_tickets[:10],
                         panels=panels[:5])

@app.route('/tickets')
def tickets_page():
    """Tickets management page"""
    status_filter = request.args.get('status', 'all')
    category_filter = request.args.get('category', 'all')
    
    query = "SELECT * FROM tickets"
    conditions = []
    params = []
    
    if status_filter != 'all':
        conditions.append("status = ?")
        params.append(status_filter)
    
    if category_filter != 'all':
        conditions.append("category = ?")
        params.append(category_filter)
    
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    
    query += " ORDER BY created_at DESC"
    
    tickets = db.execute_query(query, params if params else None)
    if not isinstance(tickets, list):
        tickets = []
    
    # Convert tickets to dict format for easier template usage
    tickets_list = []
    for ticket in tickets:
        ticket_dict = dict(ticket)
        if ticket_dict['form_data']:
            try:
                ticket_dict['form_data'] = json.loads(ticket_dict['form_data'])
            except:
                ticket_dict['form_data'] = {}
        else:
            ticket_dict['form_data'] = {}
        tickets_list.append(ticket_dict)
    
    return render_template('tickets.html', 
                         tickets=tickets_list,
                         categories=TICKET_CATEGORIES,
                         current_status=status_filter,
                         current_category=category_filter)

@app.route('/ticket/<ticket_id>')
def ticket_detail(ticket_id):
    """Individual ticket detail page"""
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        return "Ticket not found", 404
    
    if ticket['form_data']:
        try:
            ticket['form_data'] = json.loads(ticket['form_data'])
        except:
            ticket['form_data'] = {}
    else:
        ticket['form_data'] = {}
    
    # Get transcript info
    transcript = db.execute_query("SELECT * FROM transcripts WHERE ticket_id = ?", (ticket_id,))
    if isinstance(transcript, list) and len(transcript) > 0:
        ticket['transcript'] = dict(transcript[0])
    else:
        ticket['transcript'] = None
    
    return render_template('ticket_detail.html', ticket=ticket, categories=TICKET_CATEGORIES)

@app.route('/panels')
def panels_page():
    """Panels management page"""
    panels = db.execute_query("SELECT * FROM panels ORDER BY created_at DESC")
    if not isinstance(panels, list):
        panels = []
    
    panels_list = []
    for panel in panels:
        panel_dict = dict(panel)
        if panel_dict['categories']:
            try:
                panel_dict['categories'] = json.loads(panel_dict['categories'])
            except:
                panel_dict['categories'] = []
        else:
            panel_dict['categories'] = []
        
        if panel_dict['support_roles']:
            try:
                panel_dict['support_roles'] = json.loads(panel_dict['support_roles'])
            except:
                panel_dict['support_roles'] = []
        else:
            panel_dict['support_roles'] = []
        
        panels_list.append(panel_dict)
    
    return render_template('panels.html', panels=panels_list, categories=TICKET_CATEGORIES)

@app.route('/analytics')
def analytics_page():
    """Analytics and statistics page"""
    # Get all tickets for analysis
    all_tickets = db.execute_query("SELECT * FROM tickets")
    if not isinstance(all_tickets, list):
        all_tickets = []
    
    # Category breakdown
    category_stats = {}
    for category in TICKET_CATEGORIES:
        category_tickets = [t for t in all_tickets if t['category'] == category]
        category_stats[category] = {
            'total': len(category_tickets),
            'open': len([t for t in category_tickets if t['status'] == 'open']),
            'closed': len([t for t in category_tickets if t['status'] == 'closed']),
            'claimed': len([t for t in category_tickets if t['claimed_by'] is not None])
        }
    
    # User statistics
    user_stats = {}
    for ticket in all_tickets:
        user_id = ticket['user_id']
        if user_id not in user_stats:
            user_stats[user_id] = {'total': 0, 'open': 0, 'closed': 0}
        user_stats[user_id]['total'] += 1
        if ticket['status'] == 'open':
            user_stats[user_id]['open'] += 1
        elif ticket['status'] == 'closed':
            user_stats[user_id]['closed'] += 1
    
    # Get top users by ticket count
    top_users = sorted(user_stats.items(), key=lambda x: x[1]['total'], reverse=True)[:10]
    
    # Recent activity
    recent_tickets = sorted(all_tickets, key=lambda x: x['created_at'], reverse=True)[:20]
    
    return render_template('analytics.html', 
                         category_stats=category_stats,
                         top_users=top_users,
                         recent_tickets=recent_tickets,
                         total_tickets=len(all_tickets),
                         categories=TICKET_CATEGORIES)

@app.route('/api/ticket/<ticket_id>/status', methods=['POST'])
def update_ticket_status(ticket_id):
    """API endpoint to update ticket status"""
    data = request.get_json()
    new_status = data.get('status')
    
    if new_status not in ['open', 'closed']:
        return jsonify({'error': 'Invalid status'}), 400
    
    if new_status == 'closed':
        db.close_ticket(ticket_id)
    else:
        db.execute_query("UPDATE tickets SET status = ? WHERE ticket_id = ?", (new_status, ticket_id))
    
    return jsonify({'success': True})

@app.route('/api/ticket/<ticket_id>/claim', methods=['POST'])
def claim_ticket_api(ticket_id):
    """API endpoint to claim/unclaim ticket"""
    data = request.get_json()
    action = data.get('action')
    user_id = data.get('user_id')
    
    if action == 'claim':
        db.claim_ticket(ticket_id, user_id)
    elif action == 'unclaim':
        db.unclaim_ticket(ticket_id)
    else:
        return jsonify({'error': 'Invalid action'}), 400
    
    return jsonify({'success': True})

@app.route('/api/stats')
def api_stats():
    """API endpoint for real-time statistics"""
    all_tickets = db.execute_query("SELECT * FROM tickets")
    if not isinstance(all_tickets, list):
        all_tickets = []
    
    stats = {
        'total': len(all_tickets),
        'open': len([t for t in all_tickets if t['status'] == 'open']),
        'closed': len([t for t in all_tickets if t['status'] == 'closed']),
        'claimed': len([t for t in all_tickets if t['claimed_by'] is not None and t['status'] == 'open'])
    }
    
    return jsonify(stats)

@socketio.on('connect')
def handle_connect():
    """Handle socket connection"""
    emit('connected', {'message': 'Connected to ticket dashboard'})

@socketio.on('request_stats')
def handle_stats_request():
    """Handle real-time stats request"""
    all_tickets = db.execute_query("SELECT * FROM tickets")
    if not isinstance(all_tickets, list):
        all_tickets = []
    
    stats = {
        'total': len(all_tickets),
        'open': len([t for t in all_tickets if t['status'] == 'open']),
        'closed': len([t for t in all_tickets if t['status'] == 'closed']),
        'claimed': len([t for t in all_tickets if t['claimed_by'] is not None and t['status'] == 'open'])
    }
    
    emit('stats_update', stats)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, use_reloader=True, log_output=True)
