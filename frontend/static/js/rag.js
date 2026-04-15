const RAG_API_BASE = `${window.location.protocol}//${window.location.host}/api/rag`;

const ragManager = {
    documents: [],
    maxDocuments: 50,
    initialized: false,

    async init() {
        if (this.initialized) {
            await this.loadDocuments();
            return;
        }

        this.bindEvents();
        this.initialized = true;
        await this.loadDocuments();
    },

    bindEvents() {
        const uploadBtn = document.getElementById('rag-upload-btn');
        const fileInput = document.getElementById('rag-file-input');
        const confirmUploadBtn = document.getElementById('rag-confirm-upload');
        const closeModalBtn = document.getElementById('rag-modal-close');
        const toggleBtn = document.getElementById('rag-toggle-btn');
        const closeBtn = document.getElementById('rag-close-btn');

        if (uploadBtn) {
            uploadBtn.addEventListener('click', () => this.showUploadModal());
        }
        if (fileInput) {
            fileInput.addEventListener('change', (event) => this.handleFileSelect(event));
        }
        if (confirmUploadBtn) {
            confirmUploadBtn.addEventListener('click', () => {
                void this.uploadFile();
            });
        }
        if (closeModalBtn) {
            closeModalBtn.addEventListener('click', () => this.hideUploadModal());
        }
        if (toggleBtn) {
            toggleBtn.addEventListener('click', () => this.togglePanel());
        }
        if (closeBtn) {
            closeBtn.addEventListener('click', () => this.closePanel());
        }

        document.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape') {
                return;
            }

            const modal = document.getElementById('rag-upload-modal');
            if (modal?.style.display === 'flex') {
                this.hideUploadModal();
                return;
            }

            this.closePanel();
        });
    },

    setPanelFeedback(message = '', type = 'info') {
        const feedback = document.getElementById('rag-inline-feedback');
        if (!feedback) return;

        feedback.textContent = message;
        feedback.className = `rag-inline-feedback ${type}`;
        feedback.style.display = message ? 'block' : 'none';
    },

    setModalFeedback(message = '', type = 'info') {
        const feedback = document.getElementById('rag-modal-feedback');
        if (!feedback) return;

        feedback.textContent = message;
        feedback.className = `rag-modal-feedback ${type}`;
        feedback.style.display = message ? 'block' : 'none';
    },

    notify(message, type = 'info') {
        this.setPanelFeedback(message, type);
        window.appUi?.showToast?.(message, type === 'error' ? 'error' : type);
    },

    async loadDocuments() {
        try {
            this.setPanelFeedback('Syncing knowledge files...', 'info');
            const response = await fetch(`${RAG_API_BASE}/documents`, {
                credentials: 'include'
            });

            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(window.appUi?.normalizeMessage?.(data.error || 'Failed to load the knowledge base.') || 'Failed to load the knowledge base.');
            }

            this.documents = data.documents || [];
            this.maxDocuments = data.max_allowed || 50;

            this.renderDocumentList();
            this.updateStatus();
            this.setPanelFeedback('', 'info');
        } catch (error) {
            console.error('Failed to load the knowledge base:', error);
            this.renderDocumentList();
            this.setPanelFeedback(error.message || 'Failed to load the knowledge base.', 'error');
        }
    },

    renderDocumentList() {
        const listContainer = document.getElementById('rag-document-list');
        if (!listContainer) return;

        if (!Array.isArray(this.documents) || this.documents.length === 0) {
            listContainer.innerHTML = `
                <div class="rag-empty-state">
                    <p>No knowledge files yet</p>
                    <small>Upload PDF, TXT, DOCX, or MD files and the assistant will reference them automatically.</small>
                </div>
            `;
            return;
        }

        listContainer.innerHTML = this.documents.map((doc) => `
            <div class="rag-document-item" data-id="${doc.id}">
                <div class="rag-doc-icon">${this.getFileIcon(doc.file_type)}</div>
                <div class="rag-doc-info">
                    <div class="rag-doc-name" title="${doc.filename}">${doc.filename}</div>
                    <div class="rag-doc-meta">
                        <span>${this.formatFileSize(doc.file_size)}</span>
                        <span>·</span>
                        <span>${doc.chunk_count} chunks</span>
                        <span>·</span>
                        <span class="rag-doc-status ${doc.status}">${this.getStatusText(doc.status)}</span>
                    </div>
                </div>
                <button class="rag-doc-delete" data-delete-id="${doc.id}" title="Delete document">
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
                        <path d="M5.5 5.5A.5.5 0 0 1 6 6v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5zm2.5 0a.5.5 0 0 1 .5.5v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5zm3 .5a.5.5 0 0 0-1 0v6a.5.5 0 0 0 1 0V6z"/>
                        <path fill-rule="evenodd" d="M14.5 3a1 1 0 0 1-1 1H13v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4h-.5a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1H6a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1h3.5a1 1 0 0 1 1 1v1zM4.118 4 4 4.059V13a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1V4.059L11.882 4H4.118zM2.5 3V2h11v1h-11z"/>
                    </svg>
                </button>
            </div>
        `).join('');

        listContainer.querySelectorAll('[data-delete-id]').forEach((button) => {
            button.addEventListener('click', () => {
                void this.deleteDocument(button.dataset.deleteId);
            });
        });
    },

    updateStatus() {
        const statusEl = document.getElementById('rag-status');
        if (!statusEl) return;

        const processedCount = this.documents.filter((item) => item.status === 'processed').length;
        statusEl.textContent = `${processedCount}/${this.maxDocuments}`;
    },

    openPanel() {
        const panel = document.getElementById('rag-panel');
        if (panel) {
            window.live2DAvatarBridge?.closePanel?.();
            window.appUi?.closeTtsSettings?.();
            panel.classList.add('expanded');
        }
    },

    closePanel() {
        const panel = document.getElementById('rag-panel');
        if (panel) {
            panel.classList.remove('expanded');
        }
    },

    togglePanel() {
        const panel = document.getElementById('rag-panel');
        if (panel) {
            if (panel.classList.contains('expanded')) {
                this.closePanel();
                return;
            }
            this.openPanel();
        }
    },

    showUploadModal() {
        const modal = document.getElementById('rag-upload-modal');
        const fileInput = document.getElementById('rag-file-input');
        const preview = document.getElementById('rag-file-preview');
        if (!modal) return;

        modal.style.display = 'flex';
        if (fileInput) fileInput.value = '';
        if (preview) preview.innerHTML = '';
        this.setModalFeedback('', 'info');
    },

    hideUploadModal() {
        const modal = document.getElementById('rag-upload-modal');
        if (modal) {
            modal.style.display = 'none';
        }
    },

    handleFileSelect(event) {
        const file = event.target.files?.[0];
        const preview = document.getElementById('rag-file-preview');
        if (!preview) return;

        this.setModalFeedback('', 'info');

        if (!file) {
            preview.innerHTML = '';
            return;
        }

        preview.innerHTML = `
            <div class="rag-file-preview-item">
                <span class="rag-file-icon">${this.getFileIcon(file.name.split('.').pop())}</span>
                <span class="rag-file-name">${file.name}</span>
                <span class="rag-file-size">${this.formatFileSize(file.size)}</span>
            </div>
        `;
    },

    validateFile(file) {
        if (!file) {
            return 'Choose a file first.';
        }
        if (file.size > 10 * 1024 * 1024) {
            return 'The file is too large. Maximum size: 10MB.';
        }

        const allowedTypes = ['pdf', 'txt', 'docx', 'md'];
        const extension = file.name.split('.').pop()?.toLowerCase();
        if (!allowedTypes.includes(extension)) {
            return `Supported file types: ${allowedTypes.join(', ').toUpperCase()}.`;
        }

        return '';
    },

    async uploadFile() {
        const fileInput = document.getElementById('rag-file-input');
        const confirmBtn = document.getElementById('rag-confirm-upload');
        const file = fileInput?.files?.[0];

        const validationError = this.validateFile(file);
        if (validationError) {
            this.setModalFeedback(validationError, 'error');
            return;
        }

        confirmBtn.disabled = true;
        confirmBtn.textContent = 'Uploading...';
        this.setModalFeedback('Uploading and processing your file. This may take a moment...', 'info');

        try {
            const formData = new FormData();
            formData.append('file', file);

            const response = await fetch(`${RAG_API_BASE}/upload`, {
                method: 'POST',
                credentials: 'include',
                body: formData
            });

            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(window.appUi?.normalizeMessage?.(data.error || 'Upload failed.') || 'Upload failed.');
            }

            this.hideUploadModal();
            await this.loadDocuments();
            this.notify('Document uploaded. Future answers can use it as retrieval context.', 'success');
        } catch (error) {
            console.error('Upload failed:', error);
            this.setModalFeedback(error.message || 'Upload failed.', 'error');
        } finally {
            confirmBtn.disabled = false;
            confirmBtn.textContent = 'Upload';
        }
    },

    async deleteDocument(documentId) {
        const confirmed = await window.appUi?.showConfirmDialog?.({
            title: 'Delete knowledge file',
            message: 'This cannot be undone. The related vector data will also be removed.',
            confirmText: 'Delete',
            cancelText: 'Cancel',
            danger: true
        });

        if (!confirmed) {
            return;
        }

        try {
            const response = await fetch(`${RAG_API_BASE}/documents/${documentId}`, {
                method: 'DELETE',
                credentials: 'include'
            });
            const data = await response.json().catch(() => ({}));
            if (!response.ok) {
                throw new Error(window.appUi?.normalizeMessage?.(data.error || 'Delete failed.') || 'Delete failed.');
            }

            await this.loadDocuments();
            this.notify('Document deleted.', 'success');
        } catch (error) {
            console.error('Delete failed:', error);
            this.notify(error.message || 'Delete failed.', 'error');
        }
    },

    getFileIcon(fileType) {
        const icons = {
            pdf: '📄',
            txt: '📝',
            docx: '📘',
            md: '📋'
        };
        return icons[String(fileType).toLowerCase()] || '📁';
    },

    formatFileSize(bytes) {
        if (!Number.isFinite(bytes)) return '--';
        if (bytes < 1024) return `${bytes} B`;
        if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
        return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    },

    getStatusText(status) {
        const statusMap = {
            uploading: 'Uploading',
            processing: 'Processing',
            processed: 'Ready',
            failed: 'Failed'
        };
        return statusMap[status] || status;
    }
};

document.addEventListener('DOMContentLoaded', () => {
    if (window.location.pathname !== '/chat' && window.location.pathname !== '/chat.html') {
        return;
    }

    window.addEventListener('chat-auth-ready', () => {
        void ragManager.init();
    });

    if (window.appSession?.authenticated) {
        void ragManager.init();
    }
});

window.ragManager = ragManager;
