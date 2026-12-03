document.addEventListener('DOMContentLoaded', function() {
    const interactionPanel = document.getElementById('interaction-panel');
    if (!interactionPanel) return;

    const agentType = interactionPanel.dataset.agentType;
    const form = document.getElementById('agent-form');
    const input = document.getElementById('agent-input');

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const userInput = input.value.trim();
        if (!userInput) return;

        const endpointMap = {
            explainer: { func: handleExplain, loader: 'The Explainer is consulting the archives...' },
            summarizer: { func: handleSummarize, loader: 'The Summarizer is distilling the essence...' },
            quizmaster: { func: handleQuiz, loader: 'The Quizmaster is forging your challenge...' }
        };

        const handler = endpointMap[agentType];
        if (handler) {
            handler.func(userInput, handler.loader);
        }
        
        input.value = '';
    });

    const escapeHtml = (text) => {
        const div = document.createElement('div');
        div.textContent = String(text ?? '');
        return div.innerHTML;
    };

    async function postJson(url, body) {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        return response.json();
    }

    const createLoader = (message) => `<div class="message loader-message"><span class="sender">Oracle</span>${message}</div>`;

    async function handleExplain(question, loaderMessage) {
        addMessageToChat('You', escapeHtml(question));
        addMessageToChat('Explainer', createLoader(loaderMessage), true);

        try {
            const data = await postJson('/api/explain', { question });
            let agentMessage = escapeHtml(data.explanation || data.error || 'My apologies, the connection to the archives is unclear.')
                .replace(/\n/g, '<br>');
            if (data.sources && data.sources.length > 0) {
                agentMessage += `<br><br><small>Sources consulted: ${data.sources.map(escapeHtml).join(', ')}</small>`;
            }
            updateLastMessage('Explainer', agentMessage);
        } catch (error) {
            updateLastMessage('Explainer', 'A connection error has occurred. The ether is disturbed.');
        }
    }

    async function handleSummarize(topic, loaderMessage) {
        const summaryOutput = document.getElementById('summary-output');
        summaryOutput.innerHTML = createLoader(loaderMessage);
        try {
            const data = await postJson('/api/summarize', { topic });
            if (data.summary && typeof data.summary === 'object') {
                const summary = data.summary;
                const sources = (data.sources || []).length
                    ? `<p><small>Sources: ${data.sources.map(escapeHtml).join(', ')}</small></p>`
                    : '';
                summaryOutput.innerHTML = `
                    <h3>Overview</h3>
                    <p>${escapeHtml(summary.overview || 'Not available.')}</p>
                    <h3>Key Points</h3>
                    <ul>${(summary.key_points || []).map(point => `<li>${escapeHtml(point)}</li>`).join('')}</ul>
                    <h3>Conclusion</h3>
                    <p>${escapeHtml(summary.conclusion || 'Not available.')}</p>
                    ${sources}
                `;
            } else {
                summaryOutput.innerText = data.error || data.message || 'Failed to retrieve a summary.';
            }
        } catch (error) {
            summaryOutput.innerText = 'A connection error has occurred. The ether is disturbed.';
        }
    }

    async function handleQuiz(topic, loaderMessage) {
        const quizOutput = document.getElementById('quiz-output');
        quizOutput.innerHTML = createLoader(loaderMessage);
        try {
            const data = await postJson('/api/quiz', { topic });
            if (data.error) {
                quizOutput.innerText = data.error;
                return;
            }
            renderQuiz(data.quiz || [], data.quiz_id);
        } catch (error) {
            quizOutput.innerText = 'A connection error has occurred. The ether is disturbed.';
        }
    }

    function addMessageToChat(sender, message, isLoader = false) {
        const chatBox = document.getElementById('chat-box');
        if (!chatBox) return;
        const messageElement = document.createElement('div');
        messageElement.classList.add('message');
        if (sender.toLowerCase() === 'you') {
            messageElement.classList.add('user');
        }
        if (isLoader) {
            messageElement.classList.add('loader-message');
        }

        messageElement.innerHTML = `<span class="sender">${sender}</span> ${message}`;
        chatBox.appendChild(messageElement);
        chatBox.scrollTop = chatBox.scrollHeight;
    }
    
    function updateLastMessage(sender, message) {
        const chatBox = document.getElementById('chat-box');
        const loaderMessage = chatBox.querySelector('.loader-message');
        if (loaderMessage) {
            loaderMessage.innerHTML = `<span class="sender">${sender}</span> ${message}`;
            loaderMessage.classList.remove('loader-message');
        }
    }

    function renderQuiz(quizData, quizId) {
        const quizOutput = document.getElementById('quiz-output');
        if (!quizOutput) return;
        quizOutput.innerHTML = '';
        if (quizData.length === 0) {
            quizOutput.innerText = 'The Quizmaster could not forge a challenge for this topic.';
            return;
        }

        const questionEls = quizData.map((q, index) => {
            const qContainer = document.createElement('div');
            qContainer.className = 'quiz-question';
            let optionsHTML = '';
            for (const [key, value] of Object.entries(q.options || {})) {
                optionsHTML += `<label class="quiz-option" data-key="${escapeHtml(key)}"><input type="radio" name="q${index}" value="${escapeHtml(key)}"> ${escapeHtml(key)}: ${escapeHtml(value)}</label>`;
            }
            qContainer.innerHTML = `
                <p><strong>Q${index + 1}: ${escapeHtml(q.question)}</strong></p>
                <div class="options">${optionsHTML}</div>
                <p class="answer" style="display:none;"></p>
            `;
            quizOutput.appendChild(qContainer);
            return qContainer;
        });

        const footer = document.createElement('div');
        footer.className = 'quiz-footer';
        footer.innerHTML = '<button class="reveal-btn submit-quiz-btn">Submit Answers</button><p class="quiz-score" style="display:none;"></p>';
        quizOutput.appendChild(footer);
        const submitBtn = footer.querySelector('button');
        const scoreEl = footer.querySelector('.quiz-score');

        submitBtn.addEventListener('click', async () => {
            const answers = {};
            questionEls.forEach((el, i) => {
                const picked = el.querySelector(`input[name="q${i}"]:checked`);
                if (picked) answers[String(i)] = picked.value;
            });
            const unanswered = quizData.length - Object.keys(answers).length;
            if (unanswered > 0 && !submitBtn.dataset.confirmed) {
                scoreEl.textContent = `You've left ${unanswered} unanswered. Press Submit again to mark the quiz anyway.`;
                scoreEl.style.display = 'block';
                submitBtn.dataset.confirmed = 'yes';
                return;
            }

            submitBtn.disabled = true;
            try {
                const data = await postJson(`/api/quiz/${quizId}/submit`, { answers });
                if (data.error) throw new Error(data.error);

                data.results.forEach((r, i) => {
                    const el = questionEls[i];
                    el.classList.add(r.correct ? 'is-correct' : 'is-wrong');
                    el.querySelectorAll('input').forEach(input => { input.disabled = true; });
                    el.querySelectorAll('.quiz-option').forEach(label => {
                        if (label.dataset.key === r.correct_answer) label.classList.add('right-answer');
                        else if (label.dataset.key === r.chosen) label.classList.add('wrong-answer');
                    });
                    const answerEl = el.querySelector('.answer');
                    const verdict = r.correct ? 'Correct.' : (r.chosen ? `Not quite. The answer is ${r.correct_answer}.` : `Unanswered. The answer is ${r.correct_answer}.`);
                    answerEl.textContent = r.explanation ? `${verdict} ${r.explanation}` : verdict;
                    answerEl.style.display = 'block';
                });

                const pct = Math.round(100 * data.score / data.total);
                const best = data.attempts > 1 ? ` Your best on this topic: ${data.best}% over ${data.attempts} attempts.` : '';
                scoreEl.textContent = `You scored ${data.score} out of ${data.total} (${pct}%).${best}`;
                scoreEl.style.display = 'block';
                submitBtn.style.display = 'none';
            } catch (error) {
                scoreEl.textContent = error.message || 'Could not submit the quiz. Please try again.';
                scoreEl.style.display = 'block';
                submitBtn.disabled = false;
            }
        });
    }
});
