"""CSS styles for the Letta Notebook chat widget."""

CHAT_CSS = """
<style>
.letta-container {
    font-family: 'SF Pro Text', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    border: 1px solid #2d2d2d;
    border-radius: 12px;
    overflow: hidden;
    background: #1a1a2e;
    box-shadow: 0 4px 24px rgba(0, 0, 0, 0.3);
}

.letta-header {
    background: linear-gradient(135deg, #6c5ce7, #a855f7);
    padding: 12px 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 1px solid rgba(255,255,255,0.1);
}

.letta-header-title {
    color: #fff;
    font-weight: 600;
    font-size: 14px;
    letter-spacing: 0.3px;
}

.letta-header-badge {
    background: rgba(255,255,255,0.15);
    color: #e0d4ff;
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 10px;
    font-weight: 500;
}

.letta-messages {
    max-height: 500px;
    overflow-y: auto;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    background: #16162a;
}

.letta-messages::-webkit-scrollbar {
    width: 6px;
}
.letta-messages::-webkit-scrollbar-track {
    background: transparent;
}
.letta-messages::-webkit-scrollbar-thumb {
    background: #3d3d5c;
    border-radius: 3px;
}

.letta-msg {
    padding: 10px 14px;
    border-radius: 10px;
    font-size: 13px;
    line-height: 1.5;
    max-width: 85%;
    word-wrap: break-word;
}

.letta-msg-user {
    background: #6c5ce7;
    color: #fff;
    align-self: flex-end;
    border-bottom-right-radius: 4px;
}

.letta-msg-assistant {
    background: #252547;
    color: #e0e0e0;
    align-self: flex-start;
    border-bottom-left-radius: 4px;
    border: 1px solid #2d2d5c;
}

.letta-msg-tool {
    background: #1e1e3a;
    color: #a0a0c0;
    align-self: flex-start;
    font-size: 12px;
    border-left: 3px solid #a855f7;
    font-family: 'SF Mono', 'Fira Code', monospace;
    padding: 8px 12px;
    max-width: 90%;
}

.letta-msg-tool .tool-name {
    color: #a855f7;
    font-weight: 600;
    margin-bottom: 4px;
}

.letta-msg-system {
    background: transparent;
    color: #666;
    text-align: center;
    font-size: 11px;
    font-style: italic;
    align-self: center;
}

.letta-msg pre {
    background: #0d0d1a;
    padding: 8px 10px;
    border-radius: 6px;
    overflow-x: auto;
    font-size: 12px;
    margin: 6px 0 2px 0;
    border: 1px solid #2a2a4a;
}

.letta-msg code {
    font-family: 'SF Mono', 'Fira Code', 'Cascadia Code', monospace;
    font-size: 12px;
}

.letta-input-row {
    display: flex;
    padding: 12px;
    gap: 8px;
    background: #1a1a2e;
    border-top: 1px solid #2d2d2d;
}

.letta-input-row input[type="text"] {
    flex: 1;
    background: #252547;
    border: 1px solid #3d3d5c;
    color: #e0e0e0;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 13px;
    outline: none;
    transition: border-color 0.2s;
}

.letta-input-row input[type="text"]:focus {
    border-color: #6c5ce7;
    box-shadow: 0 0 0 2px rgba(108, 92, 231, 0.2);
}

.letta-input-row input[type="text"]::placeholder {
    color: #5a5a7a;
}

.letta-send-btn {
    background: linear-gradient(135deg, #6c5ce7, #a855f7);
    border: none;
    color: white;
    padding: 10px 20px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    transition: opacity 0.2s, transform 0.1s;
}

.letta-send-btn:hover {
    opacity: 0.9;
    transform: translateY(-1px);
}

.letta-send-btn:active {
    transform: translateY(0);
}

.letta-send-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
    transform: none;
}

.letta-status {
    padding: 6px 16px;
    background: #1a1a2e;
    border-top: 1px solid #2d2d2d;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 11px;
    color: #5a5a7a;
}

.letta-status-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #22c55e;
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.4; }
}

.letta-status-dot.busy {
    background: #f59e0b;
}

.letta-memory-badge {
    margin-left: auto;
    background: rgba(168, 85, 247, 0.15);
    color: #a855f7;
    padding: 1px 6px;
    border-radius: 4px;
    font-size: 10px;
}

.letta-thinking {
    display: flex;
    align-items: center;
    gap: 6px;
    color: #5a5a7a;
    font-size: 12px;
    padding: 8px 14px;
    align-self: flex-start;
}

.letta-thinking-dots span {
    display: inline-block;
    width: 4px;
    height: 4px;
    background: #a855f7;
    border-radius: 50%;
    animation: dot-bounce 1.4s infinite ease-in-out;
}
.letta-thinking-dots span:nth-child(1) { animation-delay: -0.32s; }
.letta-thinking-dots span:nth-child(2) { animation-delay: -0.16s; }

@keyframes dot-bounce {
    0%, 80%, 100% { transform: scale(0); }
    40% { transform: scale(1); }
}
</style>
"""
