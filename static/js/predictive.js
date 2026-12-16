/**
 * Predictive Analysis & AI Insights Frontend Script.
 * Coordinates Chart.js rendering, NVIDIA Nemotron AI report updates, and interactive Q&A.
 */

let healthChartInstance = null;
let runwayChartInstance = null;

/**
 * Initializes Health Status Over Time and Storage Runway charts.
 */
function initPredictiveCharts(timelineData, runwayData) {
    // 1. Health Status Over Time (Chart.js)
    const ctxHealth = document.getElementById('healthTimelineChart');
    if (ctxHealth && timelineData && timelineData.dates) {
        if (healthChartInstance) {
            healthChartInstance.destroy();
        }

        healthChartInstance = new Chart(ctxHealth, {
            type: 'line',
            data: {
                labels: timelineData.dates,
                datasets: [
                    {
                        label: 'Healthy',
                        data: timelineData.healthy_series || [],
                        borderColor: '#10b981',
                        backgroundColor: 'rgba(16, 185, 129, 0.15)',
                        fill: true,
                        tension: 0.35,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    },
                    {
                        label: 'Warning',
                        data: timelineData.warning_series || [],
                        borderColor: '#f59e0b',
                        backgroundColor: 'rgba(245, 158, 11, 0.15)',
                        fill: true,
                        tension: 0.35,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    },
                    {
                        label: 'Critical',
                        data: timelineData.critical_series || [],
                        borderColor: '#ef4444',
                        backgroundColor: 'rgba(239, 68, 68, 0.15)',
                        fill: true,
                        tension: 0.35,
                        pointRadius: 4,
                        pointHoverRadius: 6
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: {
                    mode: 'index',
                    intersect: false
                },
                plugins: {
                    legend: {
                        position: 'top',
                        labels: {
                            usePointStyle: true,
                            font: { family: "'Inter', sans-serif", size: 12 }
                        }
                    },
                    tooltip: {
                        backgroundColor: '#1e293b',
                        titleFont: { family: "'Inter', sans-serif", size: 13, weight: 'bold' },
                        bodyFont: { family: "'Inter', sans-serif", size: 12 },
                        padding: 10,
                        cornerRadius: 8
                    }
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { font: { family: "'Inter', sans-serif" } }
                    },
                    y: {
                        beginAtZero: true,
                        ticks: {
                            precision: 0,
                            font: { family: "'Inter', sans-serif" }
                        },
                        grid: { color: 'rgba(226, 232, 240, 0.6)' }
                    }
                }
            }
        });
    }

    // 2. Storage Runway Projection (Horizontal Bar Chart)
    const ctxRunway = document.getElementById('storageRunwayChart');
    if (ctxRunway && runwayData && runwayData.projections) {
        if (runwayChartInstance) {
            runwayChartInstance.destroy();
        }

        const topRunways = (runwayData.projections || []).slice(0, 8);
        const labels = topRunways.map(p => `${p.computer_name} (${p.drive_letter})`);
        const days = topRunways.map(p => Math.min(365, p.days_remaining));
        const colors = topRunways.map(p => {
            if (p.urgency === 'CRITICAL') return '#ef4444';
            if (p.urgency === 'WARNING') return '#f59e0b';
            if (p.urgency === 'ATTENTION') return '#3b82f6';
            return '#10b981';
        });

        runwayChartInstance = new Chart(ctxRunway, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Days of Runway Remaining',
                    data: days,
                    backgroundColor: colors,
                    borderRadius: 6
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: '#1e293b',
                        callbacks: {
                            label: function (ctx) {
                                const idx = ctx.dataIndex;
                                const item = topRunways[idx];
                                return `Runway: ${item.days_remaining} days (~${item.daily_burn_gb} GB/day burn)`;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        beginAtZero: true,
                        title: { display: true, text: 'Estimated Days Remaining (Capped at 365d)', font: { family: "'Inter', sans-serif" } },
                        grid: { color: 'rgba(226, 232, 240, 0.6)' }
                    },
                    y: {
                        grid: { display: false },
                        ticks: { font: { family: "'Inter', sans-serif", weight: '500' } }
                    }
                }
            }
        });
    }
}

/**
 * Parses markdown in the AI insight box on initial page load.
 */
function renderInitialMarkdown() {
    const reportBox = document.getElementById('ai-report-content');
    if (reportBox && typeof marked !== 'undefined') {
        const rawContent = reportBox.textContent.trim();
        if (rawContent && !rawContent.startsWith('<')) {
            reportBox.innerHTML = marked.parse(rawContent);
        }
    }
}

/**
 * Triggers an asynchronous regeneration of AI Insights via NVIDIA Nemotron.
 */
async function refreshAIInsights() {
    const btn = document.getElementById('btn-refresh-ai');
    const spinner = document.getElementById('ai-spinner');
    const btnText = document.getElementById('ai-btn-text');
    const reportContent = document.getElementById('ai-report-content');
    const timestampElem = document.getElementById('ai-timestamp');
    const elapsedElem = document.getElementById('ai-elapsed');

    if (btn) btn.disabled = true;
    if (spinner) spinner.style.display = 'inline-block';
    if (btnText) btnText.textContent = 'Generating Nemotron AI Insights...';

    // Show temporary pulsing indicator in report body
    if (reportContent) {
        reportContent.style.opacity = '0.5';
    }

    try {
        const response = await fetch('/api/ai/insights', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ refresh: true })
        });

        if (!response.ok) {
            throw new Error(`Server returned HTTP ${response.status}`);
        }

        const data = await response.json();

        if (data.content && reportContent) {
            if (typeof marked !== 'undefined') {
                reportContent.innerHTML = marked.parse(data.content);
            } else {
                reportContent.textContent = data.content;
            }
        }

        if (data.generated_at && timestampElem) {
            timestampElem.textContent = data.generated_at;
        }

        if (data.elapsed_seconds !== undefined && elapsedElem) {
            elapsedElem.textContent = `${data.elapsed_seconds}s`;
        }

        // Show toast feedback if available
        if (window.showToast) {
            window.showToast('NVIDIA Nemotron AI insights updated successfully.', 'success');
        }

    } catch (err) {
        console.error('Failed to refresh AI insights:', err);
        if (window.showToast) {
            window.showToast(`Failed to generate insights: ${err.message}`, 'error');
        } else {
            alert(`Error generating AI insights: ${err.message}`);
        }
    } finally {
        if (btn) btn.disabled = false;
        if (spinner) spinner.style.display = 'none';
        if (btnText) btnText.textContent = 'Refresh AI Insights';
        if (reportContent) reportContent.style.opacity = '1';
    }
}

/**
 * Copies the raw markdown of the AI diagnostic report to clipboard.
 */
function copyAIReport() {
    const reportBox = document.getElementById('ai-report-content');
    if (!reportBox) return;

    const textToCopy = reportBox.innerText;
    navigator.clipboard.writeText(textToCopy).then(() => {
        const copyBtn = document.getElementById('btn-copy-ai');
        if (copyBtn) {
            const orig = copyBtn.innerHTML;
            copyBtn.innerHTML = '✓ Copied!';
            setTimeout(() => { copyBtn.innerHTML = orig; }, 2000);
        }
    }).catch(err => {
        console.error('Copy failed:', err);
    });
}

/**
 * Pre-fills question input from recommendation chips (Legacy alias).
 */
function setQuickQuestion(q) {
    handleQuickChip(q);
}

/**
 * Submits question to AI (Legacy alias).
 */
function submitAIQuestion(e) {
    if (e) e.preventDefault();
    const input = document.getElementById('chat-input-field') || document.getElementById('ai-question-input');
    if (input && input.value.trim()) {
        sendChatMessage(input.value.trim());
    }
}

/* ==========================================================================
   MULTI-TURN HARDWARE DIAGNOSTIC CHATBOT CONTROLLER
   ========================================================================== */

let chatHistory = [];
const CHAT_STORAGE_KEY = 'hw_diagnostic_chat_history';

/**
 * Initializes the Hardware AI Chatbot on DOM load.
 */
function initHardwareChat() {
    const container = document.getElementById('chat-messages-container');
    const input = document.getElementById('chat-input-field');
    const welcomeTime = document.getElementById('welcome-time');

    if (!container) return;

    if (welcomeTime) {
        welcomeTime.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }

    // Load persisted session messages if any
    try {
        const saved = sessionStorage.getItem(CHAT_STORAGE_KEY);
        if (saved) {
            const parsed = JSON.parse(saved);
            if (Array.isArray(parsed) && parsed.length > 0) {
                chatHistory = parsed;
                // Render saved messages
                chatHistory.forEach((msg, idx) => {
                    appendChatBubbleToDOM(msg.role, msg.content, msg.timestamp || 'Recent', false, idx);
                });
                scrollChatToBottom();
            }
        }
    } catch (e) {
        console.warn('Could not restore chat history from session:', e);
    }

    // Auto-focus input on navigation to anchor
    if (window.location.hash === '#ai-section' && input) {
        setTimeout(() => {
            input.focus();
            const aiSec = document.getElementById('ai-section');
            if (aiSec) aiSec.scrollIntoView({ behavior: 'smooth' });
        }, 300);
    }
}

/**
 * Handles target system scope filter dropdown changes.
 */
function onScopeChange() {
    const select = document.getElementById('chat-system-scope');
    const badgeText = document.getElementById('scope-badge-text');
    if (!select || !badgeText) return;

    const val = select.value;
    if (val === 'ALL') {
        badgeText.textContent = 'Fleet';
    } else {
        badgeText.textContent = val;
    }
}

/**
 * Handles keydown on the chat textarea (Enter to send, Shift+Enter for newline).
 */
function handleChatInputKeydown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        submitChatMessage(e);
    }
}

/**
 * Handles quick suggestion chips: sets text and automatically sends the query.
 */
function handleQuickChip(promptText) {
    if (!promptText) return;
    const input = document.getElementById('chat-input-field');
    if (input) {
        input.value = promptText;
        sendChatMessage(promptText);
    }
}

/**
 * Submits user chat message from form.
 */
function submitChatMessage(e) {
    if (e) e.preventDefault();
    const input = document.getElementById('chat-input-field');
    if (!input || !input.value.trim()) return;

    const text = input.value.trim();
    input.value = '';
    sendChatMessage(text);
}

/**
 * Sends a message into the conversation thread, calls /api/ai/chat, and renders assistant response.
 */
async function sendChatMessage(userText) {
    const container = document.getElementById('chat-messages-container');
    const input = document.getElementById('chat-input-field');
    const sendBtn = document.getElementById('btn-chat-send');
    const sendText = document.getElementById('chat-send-text');
    const sendSpinner = document.getElementById('chat-send-spinner');
    const sendArrow = document.getElementById('chat-send-arrow');
    const scopeSelect = document.getElementById('chat-system-scope');

    if (!userText || !container) return;

    const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    // 1. Append user message to DOM and memory
    const userMsg = { role: 'user', content: userText, timestamp: timeStr };
    chatHistory.push(userMsg);
    saveChatToSession();
    appendChatBubbleToDOM('user', userText, timeStr);
    scrollChatToBottom();

    // 2. Set UI loading state
    if (sendBtn) sendBtn.disabled = true;
    if (input) input.disabled = true;
    if (sendText) sendText.textContent = 'Analyzing...';
    if (sendSpinner) sendSpinner.style.display = 'inline-block';
    if (sendArrow) sendArrow.style.display = 'none';

    // 3. Show typing indicator bubble
    const typingId = 'typing-indicator-' + Date.now();
    showTypingIndicator(typingId);
    scrollChatToBottom();

    const selectedScope = scopeSelect ? scopeSelect.value : 'ALL';
    const systemFilter = selectedScope !== 'ALL' ? selectedScope : null;

    try {
        const payload = {
            messages: chatHistory.map(m => ({ role: m.role, content: m.content })),
            system: systemFilter
        };

        const resp = await fetch('/api/ai/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        removeTypingIndicator(typingId);

        if (!resp.ok) {
            const errData = await resp.json().catch(() => ({}));
            throw new Error(errData.error || `Server responded with HTTP ${resp.status}`);
        }

        const data = await resp.json();
        const assistantReply = data.message ? data.message.content : (data.answer || 'No response returned.');
        const modelName = data.model || 'mistral-nemotron';

        // Update model tag in header
        const modelTag = document.getElementById('chat-model-name');
        if (modelTag) {
            const shortName = modelName.includes('/') ? modelName.split('/').pop() : modelName;
            modelTag.textContent = shortName;
        }

        const replyTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        const assistantMsg = { role: 'assistant', content: assistantReply, timestamp: replyTime };
        chatHistory.push(assistantMsg);
        saveChatToSession();

        appendChatBubbleToDOM('assistant', assistantReply, replyTime, true, chatHistory.length - 1);
        scrollChatToBottom();

    } catch (err) {
        console.error('Chat error:', err);
        removeTypingIndicator(typingId);
        const errMsg = `⚠️ **Diagnostic Service Notice**: Could not complete query (${err.message}). Please verify network connectivity or retry.`;
        appendChatBubbleToDOM('assistant', errMsg, timeStr, false);
        scrollChatToBottom();
    } finally {
        if (sendBtn) sendBtn.disabled = false;
        if (input) {
            input.disabled = false;
            input.focus();
        }
        if (sendText) sendText.textContent = 'Send';
        if (sendSpinner) sendSpinner.style.display = 'none';
        if (sendArrow) sendArrow.style.display = 'inline-block';
    }
}

/**
 * Appends a formatted chat bubble to the message viewport.
 */
function appendChatBubbleToDOM(role, content, timeStr, isMarkdown = true, msgIndex = null) {
    const container = document.getElementById('chat-messages-container');
    if (!container) return;

    const row = document.createElement('div');
    row.className = `chat-message ${role}`;
    if (msgIndex !== null) {
        row.setAttribute('data-msg-index', msgIndex);
    }

    const avatar = document.createElement('div');
    avatar.className = 'chat-avatar';
    avatar.innerHTML = role === 'user' ? '<span class="avatar-icon">👤</span>' : '<span class="avatar-icon">🧠</span>';

    const wrap = document.createElement('div');
    wrap.className = 'chat-content-wrap';

    const meta = document.createElement('div');
    meta.className = 'chat-meta';
    const sender = document.createElement('span');
    sender.className = 'chat-sender';
    sender.textContent = role === 'user' ? 'You' : 'NVIDIA Nemotron AI';
    const time = document.createElement('span');
    time.className = 'chat-time';
    time.textContent = timeStr;
    meta.appendChild(sender);
    meta.appendChild(time);

    // Copy action for assistant responses
    if (role === 'assistant') {
        const copyBtn = document.createElement('button');
        copyBtn.className = 'btn-copy-bubble';
        copyBtn.type = 'button';
        copyBtn.title = 'Copy response text';
        copyBtn.innerHTML = '📋 Copy';
        copyBtn.onclick = function () {
            navigator.clipboard.writeText(content).then(() => {
                copyBtn.innerHTML = '✓ Copied';
                setTimeout(() => { copyBtn.innerHTML = '📋 Copy'; }, 2000);
            }).catch(e => console.warn('Copy failed:', e));
        };
        meta.appendChild(copyBtn);
    }

    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble';

    if (role === 'assistant' && typeof marked !== 'undefined') {
        bubble.innerHTML = marked.parse(content);
    } else if (role === 'assistant') {
        bubble.textContent = content;
    } else {
        // User text is sanitized via textContent
        bubble.textContent = content;
    }

    wrap.appendChild(meta);
    wrap.appendChild(bubble);
    row.appendChild(avatar);
    row.appendChild(wrap);

    container.appendChild(row);
}

/**
 * Displays an animated typing indicator bubble.
 */
function showTypingIndicator(id) {
    const container = document.getElementById('chat-messages-container');
    if (!container) return;

    const row = document.createElement('div');
    row.className = 'chat-message assistant typing-row';
    row.id = id;

    row.innerHTML = `
        <div class="chat-avatar">
            <span class="avatar-icon">🧠</span>
        </div>
        <div class="chat-content-wrap">
            <div class="chat-bubble typing-bubble">
                <span class="typing-dot"></span>
                <span class="typing-dot"></span>
                <span class="typing-dot"></span>
                <span class="typing-label">Analyzing hardware telemetry...</span>
            </div>
        </div>
    `;

    container.appendChild(row);
}

/**
 * Removes the animated typing indicator.
 */
function removeTypingIndicator(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
}

/**
 * Scrolls chat messages viewport smoothly to bottom.
 */
function scrollChatToBottom() {
    const container = document.getElementById('chat-messages-container');
    if (container) {
        container.scrollTop = container.scrollHeight;
    }
}

/**
 * Saves chat history array into sessionStorage.
 */
function saveChatToSession() {
    try {
        sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(chatHistory));
    } catch (e) {
        console.warn('Session storage write error:', e);
    }
}

/**
 * Clears chat messages and resets conversation.
 */
function clearChatHistory() {
    if (chatHistory.length > 0 && !confirm('Clear current diagnostic chat conversation?')) {
        return;
    }

    chatHistory = [];
    try {
        sessionStorage.removeItem(CHAT_STORAGE_KEY);
    } catch (e) { }

    const container = document.getElementById('chat-messages-container');
    if (container) {
        // Remove all messages except the welcome greeting
        const messages = container.querySelectorAll('.chat-message');
        messages.forEach(m => {
            if (m.id !== 'chat-welcome-msg') {
                m.remove();
            }
        });
    }

    if (window.showToast) {
        window.showToast('Chat history cleared.', 'info');
    }
}

/**
 * Exports conversation transcript as a Markdown document download.
 */
function exportChatTranscript() {
    if (chatHistory.length === 0) {
        alert('No conversation messages to export yet.');
        return;
    }

    const scopeSelect = document.getElementById('chat-system-scope');
    const scope = scopeSelect ? scopeSelect.value : 'Fleet';
    const dateStr = new Date().toISOString().slice(0, 19).replace('T', ' ');

    let md = `# Hardware Diagnostic AI Conversation Transcript\n`;
    md += `**Generated**: ${dateStr}\n`;
    md += `**Scope**: ${scope}\n`;
    md += `**Engine**: NVIDIA NIM Mistral-Nemotron\n\n---\n\n`;

    chatHistory.forEach(m => {
        const roleName = m.role === 'user' ? 'IT Engineer' : 'Hardware AI Assistant';
        md += `### ${roleName} (${m.timestamp || ''})\n\n${m.content}\n\n---\n\n`;
    });

    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `hardware_ai_transcript_${Date.now()}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
}
