/**
 * Ease Health — Voice Module
 * Provides Speech-to-Text (STT) via SpeechRecognition API
 * and Text-to-Speech (TTS) via SpeechSynthesis API.
 * 
 * Usage:
 *   <script src="/static/js/voice.js"></script>
 *   EaseVoice.speak('Hello world');
 *   EaseVoice.toggleRecording();
 */
const EaseVoice = (function() {
    'use strict';

    // === TTS (Text-to-Speech) ===
    let voices = [];
    let ttsEnabled = false;
    let selectedVoiceIndex = 0;

    function initTTS() {
        if (!('speechSynthesis' in window)) return;

        function populateVoices() {
            voices = window.speechSynthesis.getVoices();
            const voiceSelect = document.getElementById('voice-select');
            if (!voiceSelect) return;
            voiceSelect.innerHTML = '';
            
            // Smart voice selection logic
            let bestMatchIndex = 0;
            let highestScore = -1;

            voices.forEach((voice, i) => {
                const option = document.createElement('option');
                option.textContent = voice.name + ' (' + voice.lang + ')';
                option.value = i;
                
                let score = -1;
                const name = voice.name.toLowerCase();
                const lang = voice.lang.toLowerCase();

                if (lang.includes('en-us') || lang.includes('en-gb')) {
                    score = 0;
                    if (name.includes('female') || name.includes('samantha') || name.includes('karen') || name.includes('zira')) {
                        score = 7;
                    }
                    if (name.includes('google') && name.includes('us english') && name.includes('female')) {
                        score = 8;
                    }
                    if (name.includes('microsoft') && name.includes('natural')) {
                        score = 9;
                    }
                    if (name.includes('natural') || name.includes('neural')) {
                        score = 10;
                    }
                }

                if (score > highestScore) {
                    highestScore = score;
                    bestMatchIndex = i;
                }
                
                voiceSelect.appendChild(option);
            });

            if (voices.length > 0 && !voiceSelect.dataset.defaultSet) {
                voiceSelect.selectedIndex = bestMatchIndex;
                selectedVoiceIndex = bestMatchIndex;
                voiceSelect.dataset.defaultSet = '1';
            }
        }

        populateVoices();
        if (speechSynthesis.onvoiceschanged !== undefined) {
            speechSynthesis.onvoiceschanged = populateVoices;
        }

        const toggle = document.getElementById('voice-toggle');
        if (toggle) {
            ttsEnabled = toggle.checked;
            toggle.addEventListener('change', function() {
                ttsEnabled = this.checked;
            });
        }
        
        const voiceSelect = document.getElementById('voice-select');
        if (voiceSelect) {
            voiceSelect.addEventListener('change', function() {
                selectedVoiceIndex = parseInt(this.value);
            });
        }
    }

    function chunkText(text) {
        if (text.length <= 200) return [text];
        // Split by sentences roughly
        const chunks = text.match(/[^.!?]+[.!?]+/g) || [text];
        return chunks;
    }

    function doSpeak(text, onProgress) {
        return new Promise((resolve) => {
            const utterance = new SpeechSynthesisUtterance(text);
            if (voices[selectedVoiceIndex]) {
                utterance.voice = voices[selectedVoiceIndex];
            }
            utterance.rate = 0.95;
            utterance.pitch = 1.15;

            if (onProgress) {
                utterance.onboundary = function(event) {
                    if (event.name === 'word') {
                        onProgress(text.substring(0, event.charIndex + event.charLength));
                    }
                };
            }

            utterance.onend = resolve;
            utterance.onerror = resolve;

            window.speechSynthesis.speak(utterance);
        });
    }

    async function processSpeech(text, callbacks = {}) {
        const chunks = chunkText(text);
        const statusEl = document.getElementById('voice-status');
        if (statusEl) {
            statusEl.textContent = 'Speaking...';
            statusEl.classList.add('speaking');
        }
        if (callbacks.onStart) callbacks.onStart();
        
        let spokenSoFar = '';
        for (const chunk of chunks) {
            if (!('speechSynthesis' in window)) break;
            if (window.speechSynthesis.paused) {
                window.speechSynthesis.resume();
            }
            
            await doSpeak(chunk, (progressText) => {
                if (callbacks.onProgress) {
                    callbacks.onProgress(spokenSoFar + progressText);
                }
            });
            spokenSoFar += chunk + ' ';
            if (callbacks.onProgress) {
                callbacks.onProgress(spokenSoFar);
            }
        }
        
        if (statusEl) {
            statusEl.textContent = '';
            statusEl.classList.remove('speaking');
        }
        if (callbacks.onEnd) callbacks.onEnd();
    }

    function speak(text, callbacks = {}) {
        if (!ttsEnabled || !('speechSynthesis' in window)) {
            if (callbacks.onEnd) callbacks.onEnd();
            return;
        }
        // Strip markdown
        const cleanText = text.replace(/\*\*(.*?)\*\*/g, '$1').replace(/<[^>]*>/g, '');
        if (!cleanText.trim()) {
            if (callbacks.onEnd) callbacks.onEnd();
            return;
        }

        // Cancel any ongoing speech
        window.speechSynthesis.cancel();
        
        processSpeech(cleanText, callbacks);
    }

    function speakDirect(text) {
        // Speak regardless of toggle state (for manual "read aloud" buttons)
        if (!('speechSynthesis' in window)) return;
        const cleanText = text.replace(/\*\*(.*?)\*\*/g, '$1').replace(/<[^>]*>/g, '');
        if (!cleanText.trim()) return;
        
        window.speechSynthesis.cancel();
        processSpeech(cleanText);
    }

    function stopSpeaking() {
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
            const statusEl = document.getElementById('voice-status');
            if (statusEl) {
                statusEl.textContent = '';
                statusEl.classList.remove('speaking');
            }
        }
    }

    // === STT (Speech-to-Text) ===
    let recognition = null;
    let isRecording = false;

    function initSTT() {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            // Hide voice input button if not supported
            const btn = document.getElementById('voice-input-btn');
            if (btn) btn.style.display = 'none';
            return;
        }

        recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.lang = 'en-US';

        recognition.onresult = function(event) {
            const input = document.getElementById('chat-input');
            if (input) {
                let finalTrans = '';
                let interimTrans = '';
                for (let i = 0; i < event.results.length; i++) {
                    if (event.results[i].isFinal) {
                        finalTrans += event.results[i][0].transcript;
                    } else {
                        interimTrans += event.results[i][0].transcript;
                    }
                }
                
                input.value = finalTrans + interimTrans;
            }
        };

        recognition.onend = function() {
            isRecording = false;
            updateRecordingUI();
            // DO NOT auto-send. Let user review and send manually.
        };

        recognition.onerror = function(event) {
            console.error('Speech recognition error:', event.error);
            isRecording = false;
            updateRecordingUI();
        };
    }
    
    function updateRecordingUI() {
        const btn = document.getElementById('voice-input-btn');
        if (!btn) return;
        
        if (isRecording) {
            btn.classList.add('recording');
            btn.style.animation = 'pulse 1.5s infinite';
            btn.style.backgroundColor = 'var(--sage-mist, #b1dbb8)';
            btn.style.color = 'var(--forest-ink, #0f3e17)';
        } else {
            btn.classList.remove('recording');
            btn.style.animation = 'none';
            btn.style.backgroundColor = '';
            btn.style.color = '';
        }
    }

    function toggleRecording() {
        if (!recognition) {
            alert('Speech recognition is not supported in your browser. Please use Chrome or Edge.');
            return;
        }

        if (isRecording) {
            recognition.stop();
            isRecording = false;
        } else {
            recognition.start();
            isRecording = true;
        }
        updateRecordingUI();
    }

    let directCallback = null;
    let fsRecognition = null;
    
    let silenceTimeout = null;
    
    function startDirectRecognition(callback) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) return;
        
        directCallback = callback;
        if (!fsRecognition) {
            fsRecognition = new SpeechRecognition();
            fsRecognition.continuous = true;
            fsRecognition.interimResults = true;
            fsRecognition.lang = 'en-US';
            
            fsRecognition.onresult = function(event) {
                let finalTrans = '';
                let interimTrans = '';
                for (let i = 0; i < event.results.length; i++) {
                    if (event.results[i].isFinal) {
                        finalTrans += event.results[i][0].transcript;
                    } else {
                        interimTrans += event.results[i][0].transcript;
                    }
                }
                const text = finalTrans + interimTrans;
                if(directCallback) directCallback(text, false);
                
                // Clear existing timeout
                if (silenceTimeout) clearTimeout(silenceTimeout);
                // Set new timeout for 1.5 seconds of silence
                if (text.trim()) {
                    silenceTimeout = setTimeout(() => {
                        fsRecognition.stop();
                    }, 1500);
                }
            };
            
            fsRecognition.onend = function() {
                if (silenceTimeout) clearTimeout(silenceTimeout);
                if(directCallback) directCallback('', true);
                isRecording = false;
            };
        }
        
        isRecording = true;
        if (silenceTimeout) clearTimeout(silenceTimeout);
        fsRecognition.start();
    }
    
    function stopDirectRecognition() {
        if(fsRecognition) fsRecognition.stop();
        isRecording = false;
    }

    // Initialize on DOM ready
    function init() {
        initTTS();
        initSTT();
    }

    // Auto-init when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // Make toggleRecording globally available
    window.toggleVoiceInput = toggleRecording;

    return {
        init,
        speak,
        speakDirect,
        stopSpeaking,
        toggleRecording,
        startDirectRecognition,
        stopDirectRecognition,
        isRecording: () => isRecording
    };
})();
