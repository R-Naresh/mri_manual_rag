const chatForm = document.getElementById('chat-form');
const userInput = document.getElementById('user-input');
const chatBox = document.getElementById('chat-box');
const sendButton = document.getElementById('send-button');

// Auto-resize textarea
userInput.addEventListener('input', function() {
    this.style.height = 'auto';
    this.style.height = (this.scrollHeight) + 'px';
    if(this.value === '') {
        this.style.height = 'auto'; // Reset when empty
    }
});

// Handle Enter key (submit on Enter, new line on Shift+Enter)
userInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        chatForm.dispatchEvent(new Event('submit', { cancelable: true }));
    }
});

// Keep track of chat history for the backend
let chatHistory = [];

const userAvatarSVG = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="12" cy="7" r="4" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>`;

const assistantAvatarSVG = `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M12 10v4" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M12 14h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
</svg>`;

function createMessageElement(content, isUser = false) {
    const messageDiv = document.createElement('div');
    messageDiv.classList.add('message');
    messageDiv.classList.add(isUser ? 'user-message' : 'assistant-message');

    const avatar = document.createElement('div');
    avatar.classList.add('avatar');
    avatar.classList.add(isUser ? 'user-avatar' : 'assistant-avatar');
    avatar.innerHTML = isUser ? userAvatarSVG : assistantAvatarSVG;

    const contentDiv = document.createElement('div');
    contentDiv.classList.add('message-content');
    
    if (isUser) {
        // Simple plaintext rendering for user, maintain line breaks
        contentDiv.textContent = content; 
        contentDiv.style.whiteSpace = 'pre-wrap';
    } else {
        // Render Markdown for assistant
        contentDiv.innerHTML = marked.parse(content);
    }

    messageDiv.appendChild(avatar);
    messageDiv.appendChild(contentDiv);
    
    return messageDiv;
}

function showTypingIndicator() {
    const messageDiv = document.createElement('div');
    messageDiv.classList.add('message', 'assistant-message');
    messageDiv.id = 'typing-indicator';

    const avatar = document.createElement('div');
    avatar.classList.add('avatar', 'assistant-avatar');
    avatar.innerHTML = assistantAvatarSVG;

    const contentDiv = document.createElement('div');
    contentDiv.classList.add('message-content', 'typing-indicator');
    
    for (let i = 0; i < 3; i++) {
        const dot = document.createElement('div');
        dot.classList.add('dot');
        contentDiv.appendChild(dot);
    }

    messageDiv.appendChild(avatar);
    messageDiv.appendChild(contentDiv);
    chatBox.appendChild(messageDiv);
    scrollToBottom();
}

function removeTypingIndicator() {
    const indicator = document.getElementById('typing-indicator');
    if (indicator) {
        indicator.style.opacity = '0';
        indicator.style.transform = 'translateY(10px) scale(0.95)';
        setTimeout(() => indicator.remove(), 300); // Wait for transition
    }
}

function scrollToBottom() {
    chatBox.scrollTo({
        top: chatBox.scrollHeight,
        behavior: 'smooth'
    });
}

async function sendMessage(query) {
    // Add user message to UI
    chatBox.appendChild(createMessageElement(query, true));
    scrollToBottom();
    
    // Clear input and disable form
    userInput.value = '';
    userInput.style.height = 'auto'; // Reset auto-resize
    userInput.disabled = true;
    sendButton.disabled = true;

    showTypingIndicator();

    try {
        const response = await fetch('/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                query: query,
                history: chatHistory
            })
        });

        if (!response.ok) {
            throw new Error(`Server responded with ${response.status}`);
        }

        const data = await response.json();
        
        // Remove typing indicator
        removeTypingIndicator();

        // Add to history
        chatHistory.push({ role: "user", content: query });
        chatHistory.push({ role: "assistant", content: data.answer });

        // Add AI message to UI
        setTimeout(() => {
            chatBox.appendChild(createMessageElement(data.answer, false));
            scrollToBottom();
        }, 300); // slight delay allowing typing indicator fade to finish
        
    } catch (error) {
        removeTypingIndicator();
        console.error('Error fetching response:', error);
        setTimeout(() => {
            chatBox.appendChild(createMessageElement(`⚠️ Error: Could not connect to the server or retrieve a response. (${error.message})`, false));
            scrollToBottom();
        }, 300);
    } finally {
        userInput.disabled = false;
        sendButton.disabled = false;
        userInput.focus();
    }
}

chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const query = userInput.value.trim();
    if (query) {
        sendMessage(query);
    }
});
