import { useMemo, useState } from 'react';
import { LiveKitRoom, VideoConference } from '@livekit/components-react';
import '@livekit/components-styles';
import './App.css';

function App() {
  const API_BASE_URL = useMemo(
    () => import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000',
    [],
  );

  const [token, setToken] = useState<string>('');
  const [url, setUrl] = useState<string>('');
  const [participantName, setParticipantName] = useState<string>('');
  const [connected, setConnected] = useState(false);
  const [activePane, setActivePane] = useState<'join' | 'upload'>('join');

  // Upload form state
  const [uploadTitle, setUploadTitle] = useState<string>('');
  const [uploadCircularId, setUploadCircularId] = useState<string>('');
  const [uploadCategory, setUploadCategory] = useState<string>('general');
  const [uploadDate, setUploadDate] = useState<string>(() => new Date().toISOString().slice(0, 10));
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadSuccess, setUploadSuccess] = useState<string>('');
  const [uploadError, setUploadError] = useState<string>('');
  const [uploadResponse, setUploadResponse] = useState<any>(null);

  const connect = async () => {
    if (!participantName) {
      alert('Participant name is required');
      return;
    }

    try {
      const response = await fetch(`http://localhost:8000/api/get-token?participant=${encodeURIComponent(participantName)}`);
      const data = await response.json();
      setToken(data.token);
      setUrl(data.url);
      setConnected(true);
      setActivePane('upload');
    } catch (e) {
      console.error(e);
      alert('Failed to get token. Please check console for details.');
    }
  };

  const onConnected = () => {
    setConnected(true);
    console.log('Connected to room');
  }

  const onDisconnected = () => {
    setConnected(false);
    setToken('');
    console.log('Disconnected from room');
  };

  const onError = (error: Error) => {
    console.error('Error:', error);
  };

  const onSelectFiles = (e: React.ChangeEvent<HTMLInputElement>) => {
    const fileList = e.target.files;
    if (!fileList || fileList.length === 0) {
      setSelectedFiles([]);
      return;
    }
    setSelectedFiles(Array.from(fileList));
  };

  const submitUpload = async (e: React.FormEvent) => {
    e.preventDefault();

    setUploadSuccess('');
    setUploadError('');
    setUploadResponse(null);

    const title = uploadTitle.trim();
    const circularId = uploadCircularId.trim();
    const category = uploadCategory.trim() || 'general';
    const date = uploadDate.trim();
    const pdfs = selectedFiles.filter((f) => f.name.toLowerCase().endsWith('.pdf'));

    if (!title) return setUploadError('Please enter a title.');
    if (!circularId) return setUploadError('Please enter a circular_id.');
    if (!date) return setUploadError('Please select a date.');
    if (pdfs.length === 0) return setUploadError('Please select at least one PDF file.');

    const formData = new FormData();
    formData.append('title', title);
    formData.append('circular_id', circularId);
    formData.append('category', category);
    formData.append('date', date);
    pdfs.forEach((f) => formData.append('files', f));

    setUploading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/circulars/upload`, {
        method: 'POST',
        body: formData,
      });

      const raw = await res.text();
      let data: any = null;
      try {
        data = raw ? JSON.parse(raw) : null;
      } catch {
        data = null;
      }

      if (!res.ok) {
        const detail = data?.detail ?? data?.message ?? raw;
        throw new Error(`Upload failed (${res.status}). ${detail || ''}`.trim());
      }

      setUploadSuccess(data?.message ?? 'Upload successful.');
      setUploadResponse(data);
      setSelectedFiles([]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setUploadError(msg);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="container" data-lk-theme="default">
      <header className="appHeader">
        <div className="brand">
          <h1 className="title">CBSE Teaching Assistant</h1>
          <p className="subtitle">LiveKit voice + Circular PDF upload (manual)</p>
        </div>

        <div className="tabs">
          <button
            className={`tab ${activePane === 'join' ? 'active' : ''}`}
            onClick={() => setActivePane('join')}
            disabled={connected}
            type="button"
            title={connected ? 'Already connected' : 'Join the LiveKit room'}
          >
            Join
          </button>
          <button
            className={`tab ${activePane === 'upload' ? 'active' : ''}`}
            onClick={() => setActivePane('upload')}
            type="button"
          >
            Upload
          </button>
        </div>
      </header>

      <div className={`grid ${connected ? 'connectedGrid' : ''}`}>
        <aside className="left">
          {!connected && activePane === 'join' && (
            <div className="card">
              <h2>Join Room</h2>
              <form
                onSubmit={(ev) => {
                  ev.preventDefault();
                  connect();
                }}
              >
                <div className="field">
                  <label htmlFor="participant">Your Name</label>
                  <input
                    id="participant"
                    className="input"
                    type="text"
                    value={participantName}
                    onChange={(e) => setParticipantName(e.target.value)}
                    placeholder="Enter your name"
                    autoComplete="name"
                  />
                </div>
                <button className="primaryButton" type="submit">
                  Connect
                </button>
              </form>
            </div>
          )}

          {(!connected || (connected && activePane === 'upload')) && (
            <div className="card">
              <h2>Upload Circular PDFs</h2>
              <p className="cardHint">Upload one or more PDF files for a single circular. They will be processed and added to the knowledge base.</p>

              <form onSubmit={submitUpload}>
                <div className="formGrid">
                  <div className="field">
                    <label htmlFor="uploadTitle">Title</label>
                    <input
                      id="uploadTitle"
                      className="input"
                      type="text"
                      value={uploadTitle}
                      onChange={(e) => setUploadTitle(e.target.value)}
                      placeholder="e.g., Assessment Guidelines 2026"
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="uploadCircularId">circular_id</label>
                    <input
                      id="uploadCircularId"
                      className="input"
                      type="text"
                      value={uploadCircularId}
                      onChange={(e) => setUploadCircularId(e.target.value)}
                      placeholder="e.g., Acad-01/2026"
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="uploadCategory">Category</label>
                    <select
                      id="uploadCategory"
                      className="input"
                      value={uploadCategory}
                      onChange={(e) => setUploadCategory(e.target.value)}
                    >
                      <option value="general">general</option>
                      <option value="assessment">assessment</option>
                      <option value="exam">exam</option>
                      <option value="curriculum">curriculum</option>
                      <option value="circular">circular</option>
                      <option value="other">other</option>
                    </select>
                  </div>

                  <div className="field">
                    <label htmlFor="uploadDate">Date</label>
                    <input
                      id="uploadDate"
                      className="input"
                      type="date"
                      value={uploadDate}
                      onChange={(e) => setUploadDate(e.target.value)}
                    />
                  </div>
                </div>

                <div className="field">
                  <label htmlFor="uploadFiles">PDF files</label>

                  <input
                    id="uploadFiles"
                    className="fileInput"
                    type="file"
                    accept="application/pdf"
                    multiple
                    onChange={onSelectFiles}
                  />

                  <label htmlFor="uploadFiles" className="filePickerButton">
                    Choose PDF files
                  </label>

                  {selectedFiles.length > 0 && (
                    <div className="fileList">
                      <div className="fileListTitle">
                        Selected ({selectedFiles.length}):
                      </div>
                      <ul>
                        {selectedFiles.map((f) => (
                          <li key={`${f.name}-${f.size}`}>{f.name}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="hint">Only `.pdf` files are processed.</div>
                </div>

                <button className="primaryButton" type="submit" disabled={uploading}>
                  {uploading ? 'Uploading...' : 'Upload'}
                </button>

                {uploadError && <div className="message error">{uploadError}</div>}
                {uploadSuccess && <div className="message success">{uploadSuccess}</div>}

                {uploadResponse && (
                  <details className="details">
                    <summary>Server response</summary>
                    <pre>{JSON.stringify(uploadResponse, null, 2)}</pre>
                  </details>
                )}
              </form>
            </div>
          )}
        </aside>

        {connected && (
          <main className="right">
            <div className="videoCard">
              <div className="videoHeader">
                <h2 className="videoTitle">LiveKit Session</h2>
              </div>

              <LiveKitRoom
                serverUrl={url}
                token={token}
                connect={true}
                onConnected={onConnected}
                onDisconnected={onDisconnected}
                onError={onError}
                audio={true}
                video={true}
              >
                <VideoConference />
              </LiveKitRoom>
            </div>
          </main>
        )}
      </div>
    </div>
  );
}

export default App;
