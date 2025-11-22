"""
AI Video Call Backend - Python Flask + Socket.IO + MuseTalk
Unified backend handling AI conversation, TTS, and lip-sync video generation
"""

# IMPORTANT: eventlet monkey patch MUST be first, before any other imports
import eventlet
eventlet.monkey_patch()

import os
import sys
import base64
import uuid
import logging
from datetime import datetime
from typing import Dict, List, Optional
from flask import Flask, request, jsonify
from flask_socketio import SocketIO, emit
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Import custom services
from services.session_manager import SessionManager
from services.groq_service import GroqService
from services.wav2lip_lite_service import Wav2LipLiteService

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key-change-this')
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB max

# CORS configuration
CORS(app, resources={
    r"/*": {
        "origins": os.getenv('FRONTEND_URL', 'http://localhost:5173'),
        "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"],
        "supports_credentials": True
    }
})

# Socket.IO setup
socketio = SocketIO(
    app,
    cors_allowed_origins=os.getenv('FRONTEND_URL', 'http://localhost:5173'),
    max_http_buffer_size=100 * 1024 * 1024,  # 100MB
    async_mode='eventlet',
    logger=True,
    engineio_logger=True
)

# Initialize services
session_manager = SessionManager()
groq_service = GroqService()
lipsync_service = Wav2LipLiteService() if os.getenv('ENABLE_LIPSYNC', 'false').lower() == 'true' else None

# Store active connections
active_sessions = {}

# ============== REST API Endpoints ==============

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'services': {
            'groq': groq_service.is_initialized(),
            'lipsync': lipsync_service.is_initialized() if lipsync_service else False
        }
    })

@app.route('/api/session/start', methods=['POST'])
def start_session():
    """Create a new session"""
    data = request.get_json()
    mode = data.get('mode', 'chat')
    config = data.get('config', {})
    
    session_id = session_manager.create_session(mode, config)
    
    return jsonify({
        'success': True,
        'sessionId': session_id,
        'mode': mode,
        'message': 'Session created successfully'
    })

@app.route('/api/session/<session_id>/mode', methods=['POST'])
def change_session_mode(session_id):
    """Change session mode"""
    data = request.get_json()
    mode = data.get('mode')
    config = data.get('config', {})
    
    session = session_manager.get_session(session_id)
    if not session:
        return jsonify({
            'success': False,
            'message': 'Session not found'
        }), 404
    
    session_manager.change_mode(session_id, mode, config)
    
    return jsonify({
        'success': True,
        'sessionId': session_id,
        'mode': mode,
        'message': f'Mode changed to {mode}'
    })

@app.route('/api/session/<session_id>/history', methods=['GET'])
def get_session_history(session_id):
    """Get conversation history"""
    session = session_manager.get_session(session_id)
    
    if not session:
        return jsonify({
            'success': False,
            'message': 'Session not found'
        }), 404
    
    return jsonify({
        'success': True,
        'history': session['conversation_history'],
        'mode': session['mode']
    })

# ============== WebSocket Event Handlers ==============

@socketio.on('connect')
def handle_connect():
    """Handle client connection"""
    logger.info(f'Client connected: {request.sid}')
    emit('connected', {'sid': request.sid})

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    logger.info(f'Client disconnected: {request.sid}')
    
    # Clean up session if exists
    if request.sid in active_sessions:
        session_id = active_sessions[request.sid]
        logger.info(f'Cleaning up session: {session_id}')
        del active_sessions[request.sid]

@socketio.on('init-session')
def handle_init_session(data):
    """Initialize a new session"""
    try:
        session_id = data.get('sessionId')
        mode = data.get('mode', 'chat')
        config = data.get('config', {})
        
        # Create or retrieve session
        if session_id and session_manager.get_session(session_id):
            pass  # Session already exists
        else:
            session_id = session_manager.create_session(mode, config)
        
        # Store session mapping
        active_sessions[request.sid] = session_id
        
        logger.info(f'Session initialized: {session_id}, Mode: {mode}')
        
        # Generate greeting
        greeting = groq_service.generate_greeting(mode, config)
        audio_data = groq_service.text_to_speech(greeting['text'])
        
        # Add to history
        session_manager.add_message(session_id, 'ai', greeting['text'])
        
        # Emit session ready
        emit('session-ready', {
            'sessionId': session_id,
            'mode': mode,
            'greeting': greeting['text']
        })
        
        # Emit AI response
        response_data = {
            'text': greeting['text'],
            'audio': audio_data,
            'timestamp': int(datetime.now().timestamp() * 1000)
        }
        
        # Add video if lip-sync is enabled
        if lipsync_service and lipsync_service.is_initialized():
            try:
                video_data = lipsync_service.generate_lipsync_video(
                    session_id,
                    greeting['text'],
                    audio_data
                )
                response_data['video'] = video_data
            except Exception as e:
                logger.error(f'Lip-sync error: {e}')
        
        emit('ai-response', response_data)
        
    except Exception as e:
        logger.error(f'Error initializing session: {e}')
        emit('error', {'message': str(e)})

@socketio.on('change-mode')
def handle_change_mode(data):
    """Change conversation mode"""
    try:
        if request.sid not in active_sessions:
            emit('error', {'message': 'No active session'})
            return
        
        session_id = active_sessions[request.sid]
        mode = data.get('mode')
        config = data.get('config', {})
        
        # Change mode
        session_manager.change_mode(session_id, mode, config)
        logger.info(f'Mode changed to: {mode}')
        
        # Generate transition message
        transition = groq_service.generate_mode_transition(mode, config)
        audio_data = groq_service.text_to_speech(transition['text'])
        
        # Add to history
        session_manager.add_message(session_id, 'ai', transition['text'])
        
        # Emit mode changed
        emit('mode-changed', {
            'mode': mode,
            'message': transition['text']
        })
        
        # Emit AI response
        response_data = {
            'text': transition['text'],
            'audio': audio_data,
            'timestamp': int(datetime.now().timestamp() * 1000)
        }
        
        # Add video if lip-sync is enabled
        if lipsync_service and lipsync_service.is_initialized():
            try:
                video_data = lipsync_service.generate_lipsync_video(
                    session_id,
                    transition['text'],
                    audio_data
                )
                response_data['video'] = video_data
            except Exception as e:
                logger.error(f'Lip-sync error: {e}')
        
        emit('ai-response', response_data)
        
    except Exception as e:
        logger.error(f'Error changing mode: {e}')
        emit('error', {'message': str(e)})

@socketio.on('text-message')
def handle_text_message(data):
    """Handle text message from Web Speech API"""
    try:
        if request.sid not in active_sessions:
            return
        
        session_id = active_sessions[request.sid]
        text = data.get('text', '').strip()
        
        if not text:
            return
        
        logger.info(f'User said: {text}')
        
        # Add user message to history
        session_manager.add_message(session_id, 'user', text)
        
        # Get session context
        session = session_manager.get_session(session_id)
        
        # Emit thinking status
        emit('ai-thinking', {'status': 'generating'})
        
        # Generate AI response
        ai_response = groq_service.generate_response(
            text,
            session['conversation_history'],
            session['mode'],
            session['mode_specific_data']
        )
        
        logger.info(f'AI response: {ai_response["text"]}')
        
        # Update mode-specific data if returned
        if ai_response.get('mode_data'):
            session_manager.update_mode_data(session_id, ai_response['mode_data'])
        
        # Convert to speech
        audio_data = groq_service.text_to_speech(ai_response['text'])
        
        # Add AI message to history
        session_manager.add_message(session_id, 'ai', ai_response['text'])
        
        # Prepare response
        response_data = {
            'text': ai_response['text'],
            'audio': audio_data,
            'modeData': ai_response.get('mode_data'),
            'timestamp': int(datetime.now().timestamp() * 1000)
        }
        
        # Add video if lip-sync is enabled
        if lipsync_service and lipsync_service.is_initialized():
            try:
                video_data = lipsync_service.generate_lipsync_video(
                    session_id,
                    ai_response['text'],
                    audio_data
                )
                response_data['video'] = video_data
            except Exception as e:
                logger.error(f'Lip-sync error: {e}')
        
        # Send response
        emit('ai-response', response_data)
        
    except Exception as e:
        logger.error(f'Error processing text message: {e}')
        emit('error', {
            'message': 'Error processing your message',
            'error': str(e)
        })

@socketio.on('stop-ai')
def handle_stop_ai():
    """Handle user interruption"""
    logger.info('User interrupted AI')
    emit('ai-stopped')

# ============== Startup ==============

if __name__ == '__main__':
    port = int(os.getenv('PORT', 3001))
    
    logger.info('=' * 60)
    logger.info('🚀 AI Video Call Backend - Python Edition')
    logger.info('=' * 60)
    logger.info(f'📡 Server running on port {port}')
    logger.info(f'🌐 Frontend URL: {os.getenv("FRONTEND_URL", "http://localhost:5173")}')
    logger.info(f'🤖 Groq AI: {"✓ Enabled" if groq_service.is_initialized() else "✗ Disabled"}')
    logger.info(f'🎬 Lip-Sync Video: {"✓ Enabled" if lipsync_service and lipsync_service.is_initialized() else "✗ Disabled"}')
    logger.info('=' * 60)
    
    # Run with eventlet for WebSocket support
    socketio.run(
        app,
        host='0.0.0.0',
        port=port,
        debug=os.getenv('DEBUG', 'False').lower() == 'true'
    )
