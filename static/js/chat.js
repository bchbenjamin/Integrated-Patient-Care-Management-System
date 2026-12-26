/**
 * Ease Health — Unified Chat Module
 * Handles AI chat communication, typing indicators, and typed server-issued UI actions.
 * 
 * Usage:
 *   <script src="/static/js/chat.js"></script>
 *   <script>EaseChat.init({ endpoint: '/chat', role: 'patient' });</script>
 */
const EaseChat = (function() {
    'use strict';

    let config = {
        endpoint: '/chat',
        role: 'patient',
        messagesContainerId: 'chat-messages',
        inputId: 'chat-input',
    };

    function init(options) {
        Object.assign(config, options);
    }

    function addBubble(text, isUser, extraHtml, isStreaming = false) {
        let wrapper = null;
        const bubble = document.createElement('div');
        bubble.className = 'chat-bubble ' + (isUser ? 'user' : 'assistant') + ' animate-in';
        
        let html = renderMarkdown(text);
        if (extraHtml) html += extraHtml;
        bubble.innerHTML = html;

        if (!isUser) {
            wrapper = document.createElement('div');
            wrapper.className = 'chat-message-wrapper animate-in';
            
            const avatar = document.createElement('img');
            avatar.src = '/static/assets/mascot.png';
            avatar.className = 'chat-message-avatar';
            avatar.alt = 'Ease Mascot';
            
            wrapper.appendChild(avatar);
            wrapper.appendChild(bubble);
            
            if (text.trim() && !isStreaming) {
                const speakBtn = document.createElement('button');
                speakBtn.className = 'btn-speak';
                speakBtn.textContent = 'Speak';
                speakBtn.title = 'Read aloud';
                speakBtn.onclick = function() { EaseVoice.speak(text); };
                bubble.appendChild(speakBtn);
            }
        }
        
        const container = document.getElementById(config.messagesContainerId);
        const targetElement = wrapper || bubble;
        container.appendChild(targetElement);
        container.scrollTop = container.scrollHeight;
        targetElement.addEventListener('animationend', () => targetElement.classList.remove('animate-in'));
        
        return { bubble, wrapper };
    }

    function escapeHtml(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, (char) => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
        })[char]);
    }

    function renderMarkdown(text) {
        if (!text) return '';
        return escapeHtml(text).replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>');
    }

    function showTyping() {
        const typing = document.createElement('div');
        typing.id = 'typing-indicator';
        typing.className = 'chat-message-wrapper animate-in';
        
        const avatar = document.createElement('img');
        avatar.src = '/static/assets/mascot.png';
        avatar.className = 'chat-message-avatar';
        avatar.alt = 'Ease Mascot';
        
        const bubble = document.createElement('div');
        bubble.className = 'chat-bubble assistant';
        bubble.innerHTML = '<div class="typing-dots"><span></span><span></span><span></span></div>';
        
        typing.appendChild(avatar);
        typing.appendChild(bubble);
        
        const container = document.getElementById(config.messagesContainerId);
        container.appendChild(typing);
        container.scrollTop = container.scrollHeight;
    }

    function removeTyping() {
        const typing = document.getElementById('typing-indicator');
        if (typing) typing.remove();
    }

    function renderActionForm(action) {
        if (!action || typeof action !== 'object' || !action.payload || typeof action.payload !== 'object') return '';
        const payload = action.payload;
        if (action.type === 'appointment_confirmation') {
            return `
            <div class="chat-action-form" style="background:var(--cream-paper); border:1px solid var(--border-mist); border-radius:0; padding:16px; margin-top:12px;">
                <h4 style="margin:0 0 12px 0; font-family:'Cormorant Garamond',serif; font-weight:300; color:var(--forest-ink);">Confirm Appointment</h4>
                <form method="POST" action="/book" style="display:flex; flex-direction:column; gap:8px;">
                    <input type="hidden" name="doctor_id" value="${escapeHtml(payload.doctor_id)}">
                    <div><strong>Doctor:</strong> ${escapeHtml(payload.doctor_name)}</div>
                    <div><strong>Date:</strong> <input type="date" name="date" value="${escapeHtml(payload.date)}" required style="padding:4px;"></div>
                    <div><strong>Time:</strong> <input type="time" name="time" value="${escapeHtml(payload.time)}" required style="padding:4px;"></div>
                    <div><strong>Reason:</strong> <input type="text" name="reason" value="${escapeHtml(payload.reason)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <button type="submit" class="btn-primary" style="margin-top:8px;">Confirm & Book</button>
                </form>
            </div>`;
        } else if (action.type === 'prescription_confirmation') {
            const isInterval = payload.schedule_type === 'interval';
            return `
            <div class="chat-action-form" style="background:var(--cream-paper); border:1px solid var(--border-mist); border-radius:0; padding:16px; margin-top:12px;">
                <h4 style="margin:0 0 12px 0; font-family:'Cormorant Garamond',serif; font-weight:300; color:var(--forest-ink);">Confirm Prescription</h4>
                <form method="POST" action="/prescribe" style="display:flex; flex-direction:column; gap:8px;">
                    <input type="hidden" name="patient_id" value="${escapeHtml(payload.patient_id)}">
                    <div><strong>Patient:</strong> ${escapeHtml(payload.patient_name)}</div>
                    <div><strong>Medicine:</strong> <input type="text" name="medicine_name" value="${escapeHtml(payload.medicine_name)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <div><strong>Dosage:</strong> <input type="text" name="dosage" value="${escapeHtml(payload.dosage)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <div><strong>Frequency:</strong> <input type="text" name="frequency" value="${escapeHtml(payload.frequency)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <div><strong>Duration (Days):</strong> <input type="number" name="duration_days" value="${escapeHtml(payload.duration_days)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <div><strong>Schedule:</strong>
                        <select name="schedule_type" style="padding:4px;">
                            <option value="fixed_times" ${!isInterval ? 'selected' : ''}>Fixed times per day</option>
                            <option value="interval" ${isInterval ? 'selected' : ''}>Every N hours</option>
                        </select>
                    </div>
                    <div><strong>Dose Times:</strong> <input type="text" name="dose_times" value="${escapeHtml(payload.dose_times || '')}" style="padding:4px; width:100%; box-sizing:border-box;" placeholder="e.g. 08:00,14:00,20:00"></div>
                    <div><strong>Interval (hrs):</strong> <input type="number" name="interval_hours" value="${escapeHtml(payload.interval_hours == null ? '' : payload.interval_hours)}" style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <div><strong>Notes:</strong> <textarea name="notes" style="padding:4px; width:100%; box-sizing:border-box;" rows="2">${escapeHtml(payload.notes || '')}</textarea></div>
                    <button type="submit" class="btn-primary" style="margin-top:8px;">Confirm & Prescribe</button>
                </form>
            </div>`;
        } else if (action.type === 'condition_update_confirmation') {
            return `
            <div class="chat-action-form" style="background:var(--cream-paper); border:1px solid var(--border-mist); border-radius:0; padding:16px; margin-top:12px;">
                <h4 style="margin:0 0 12px 0; font-family:'Cormorant Garamond',serif; font-weight:300; color:var(--forest-ink);">Update Health Condition</h4>
                <form method="POST" action="/update_health_condition" style="display:flex; flex-direction:column; gap:8px;">
                    <div><strong>New Condition:</strong> <input type="text" name="condition" value="${escapeHtml(payload.new_condition)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <button type="submit" class="btn-primary" style="margin-top:8px;">Confirm & Update</button>
                </form>
            </div>`;
        } else if (action.type === 'preferences_update_confirmation') {
            return `
            <div class="chat-action-form" style="background:var(--cream-paper); border:1px solid var(--border-mist); border-radius:0; padding:16px; margin-top:12px;">
                <h4 style="margin:0 0 12px 0; font-family:'Cormorant Garamond',serif; font-weight:300; color:var(--forest-ink);">Update Preferences</h4>
                <form method="POST" action="/update_preferences" style="display:flex; flex-direction:column; gap:8px;">
                    <div><strong>New Preferences:</strong> <input type="text" name="preferences" value="${escapeHtml(payload.new_preferences)}" required style="padding:4px; width:100%; box-sizing:border-box;"></div>
                    <button type="submit" class="btn-primary" style="margin-top:8px;">Confirm & Update</button>
                </form>
            </div>`;
        }
        return '';
    }

    function renderUiActions(actions) {
        if (!Array.isArray(actions)) return '';
        return actions.slice(0, 4).map(renderActionForm).join('');
    }

    function sendMessage() {
        const input = document.getElementById(config.inputId);
        const text = input.value.trim();
        if (!text && !window.__pendingFile) return;

        if (window.__pendingFile) {
            const file = window.__pendingFile;
            addBubble('Uploaded: ' + file.name, true);
            input.value = '';
            showTyping();
            EaseOCR.processFile(file, text).then(ocrResult => {
                removeTyping();
                if (ocrResult.error) {
                    addBubble('Error processing file: ' + ocrResult.error, false);
                } else {
                    const reply = ocrResult.reply || ocrResult.extracted_text || 'File processed.';
                    handleVoiceReply(reply, '');
                }
            }).catch(err => {
                removeTyping();
                addBubble('Error: Failed to process file.', false);
            });
            clearFileUpload();
            return;
        }

        addBubble(text, true);
        input.value = '';
        showTyping();

        const endpoint = window.__chatEndpoint || config.endpoint;

        fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: text })
        })
        .then(response => response.json())
        .then(data => {
            removeTyping();
            const cleanText = data.reply || '';
            const actionHtml = renderUiActions(data.ui_actions);
            handleVoiceReply(cleanText, actionHtml, data.reload);
        })
        .catch(error => {
            removeTyping();
            addBubble('Error: Failed to get response.', false);
            console.error(error);
        });
    }

    function handleVoiceReply(cleanText, actionHtml, shouldReload) {
        const toggle = document.getElementById('voice-toggle');
        const voiceEnabled = toggle && toggle.checked;

        if (typeof EaseVoice !== 'undefined' && voiceEnabled) {
            const { bubble, wrapper } = addBubble('', false, '', true);
            if (wrapper) wrapper.querySelector('.chat-message-avatar').classList.add('mascot-talking');
            
            const fab = document.getElementById('chat-fab');
            const headerAvatar = document.querySelector('.chat-panel-header-left img');
            if (fab) fab.classList.add('mascot-talking');
            if (headerAvatar) headerAvatar.classList.add('mascot-talking');
            
            EaseVoice.speak(cleanText, {
                onProgress: (spokenText) => {
                    bubble.innerHTML = renderMarkdown(spokenText);
                },
                onEnd: () => {
                    bubble.innerHTML = renderMarkdown(cleanText) + actionHtml;
                    if (wrapper) wrapper.querySelector('.chat-message-avatar').classList.remove('mascot-talking');
                    if (fab) fab.classList.remove('mascot-talking');
                    if (headerAvatar) headerAvatar.classList.remove('mascot-talking');
                    
                    if (shouldReload && !actionHtml) setTimeout(() => window.location.reload(), 2000);
                }
            });
        } else {
            addBubble(cleanText, false, actionHtml);
            if (shouldReload && !actionHtml) setTimeout(() => window.location.reload(), 2000);
        }
    }

    window.sendMessage = sendMessage;

    window.openChatUI = function() {
        const fullscreen=document.getElementById('chat-fullscreen');
        const panel=document.getElementById('chat-panel');
        if(fullscreen) fullscreen.classList.remove('active');
        if(panel) panel.classList.add('active');
        const fab=document.getElementById('chat-fab'); if(fab) fab.style.display='none';
        if(sessionStorage.getItem('ease_chat_state')==='minimized') { if(panel) panel.classList.add('minimized'); }
        else sessionStorage.setItem('ease_chat_state','open');
        const input=document.getElementById('chat-input'); if(input) input.focus();
    };
    window.switchToTextChat = function() {
        EaseVoice.stopSpeaking();
        EaseVoice.stopDirectRecognition();
        document.getElementById('chat-fullscreen').classList.remove('active');
        const toggle = document.getElementById('voice-toggle');
        if (toggle) toggle.checked = false;
        
        document.getElementById('chat-panel').classList.add('active');
        if (sessionStorage.getItem('ease_chat_state') === 'minimized') {
            document.getElementById('chat-panel').classList.add('minimized');
        } else {
            sessionStorage.setItem('ease_chat_state', 'open');
        }
    };
    
    window.toggleChatMinimize = function() {
        const panel = document.getElementById('chat-panel');
        if (panel.classList.contains('minimized')) {
            panel.classList.remove('minimized');
            sessionStorage.setItem('ease_chat_state', 'open');
        } else {
            panel.classList.add('minimized');
            sessionStorage.setItem('ease_chat_state', 'minimized');
        }
    };
    
    // Auto-restore chat panel on page load if it was open or minimized
    document.addEventListener('DOMContentLoaded', () => {
        const state = sessionStorage.getItem('ease_chat_state');
        const fab = document.getElementById('chat-fab');
        if (state === 'open' || state === 'minimized') {
            // Don't auto open voice chat, only text chat since it's persistent
            document.getElementById('chat-panel').classList.add('active');
            if (fab) fab.style.display = 'none';
            if (state === 'minimized') {
                document.getElementById('chat-panel').classList.add('minimized');
            }
        } else {
            if (fab) fab.style.display = 'flex';
        }
    });

    window.closeFullscreenVoice = function() {
        document.getElementById('chat-fullscreen').classList.remove('active');
        document.getElementById('chat-fab').style.display = 'flex';
        EaseVoice.stopSpeaking();
        EaseVoice.stopDirectRecognition();
    };

    let finalFullscreenText = '';
    window.toggleFsVoiceInput = function() {
        if(EaseVoice.isRecording()) {
            EaseVoice.stopDirectRecognition();
            const btn = document.getElementById('fs-voice-btn');
            if (btn) {
                btn.style.animation = 'none';
                btn.style.backgroundColor = 'var(--keylime-wash)';
            }
        } else {
            document.getElementById('fs-text').innerHTML = '<em>Listening...</em>';
            finalFullscreenText = '';
            
            const btn = document.getElementById('fs-voice-btn');
            if (btn) {
                btn.style.animation = 'pulse 1.5s infinite';
                btn.style.backgroundColor = 'var(--sage-mist)';
            }
            
            EaseVoice.startDirectRecognition((text, isEnd) => {
                if (text) {
                    finalFullscreenText = text;
                    document.getElementById('fs-text').innerHTML = renderMarkdown(text);
                }
                if (isEnd) {
                    const btn = document.getElementById('fs-voice-btn');
                    if (btn) {
                        btn.style.animation = 'none';
                        btn.style.backgroundColor = 'var(--keylime-wash)';
                    }
                    if (finalFullscreenText.trim()) {
                        sendFullscreenMessage(finalFullscreenText.trim());
                    } else {
                        document.getElementById('fs-text').innerHTML = '<em>Didn\'t catch that. Tap the mic to try again.</em>';
                    }
                }
            });
        }
    };
    
    function sendFullscreenMessage(text) {
        document.getElementById('fs-text').innerHTML = renderMarkdown(text);
        const actionContainer = document.getElementById('fs-action-container');
        
        // Auto-submit logic for voice forms
        const existingForm = actionContainer.querySelector('form');
        const lowerText = text.toLowerCase();
        if (existingForm && (lowerText.includes('accept') || lowerText.includes('confirm') || lowerText.includes('yes') || lowerText.includes('book it') || lowerText.includes('prescribe it'))) {
            document.getElementById('fs-text').innerHTML = '<em>Processing...</em>';
            existingForm.submit();
            return;
        }

        const fsMascot = document.getElementById('fs-mascot');
        const endpoint = window.__chatEndpoint || config.endpoint;
        
        // Show loading state
        const loadingDots = '<div class="typing-dots" style="justify-content:center;"><span></span><span></span><span></span></div>';
        actionContainer.innerHTML = loadingDots;
        
        fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query: text })
        })
        .then(res => res.json())
        .then(data => {
            const cleanText = data.reply || '';
            const actionHtml = renderUiActions(data.ui_actions);
            if(fsMascot) fsMascot.classList.add('mascot-talking');
            actionContainer.innerHTML = '';
            EaseVoice.speak(cleanText, {
                onProgress: (spoken) => {
                    document.getElementById('fs-text').innerHTML = renderMarkdown(spoken);
                },
                onEnd: () => {
                    document.getElementById('fs-text').innerHTML = renderMarkdown(cleanText);
                    actionContainer.innerHTML = actionHtml;
                    if(fsMascot) fsMascot.classList.remove('mascot-talking');
                }
            });
        })
        .catch(err => {
            document.getElementById('fs-text').innerHTML = 'Error communicating with AI.';
            actionContainer.innerHTML = '';
        });
    }

    return {
        init,
        addBubble,
        sendMessage,
        showTyping,
        removeTyping
    };
})();
