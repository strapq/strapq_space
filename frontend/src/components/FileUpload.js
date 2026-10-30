import React, { useRef, useState } from 'react';
import { useUpload } from '../hooks/useUpload';

/**
 * FileUpload — Reusable file upload component with drag-and-drop, preview, and progress.
 *
 * Props:
 *   @param {string} type - 'image' | 'document' | 'video'
 *   @param {string} category - Cloudinary folder: 'photos', 'logos', 'documents', 'nin', 'licences', 'vehicles', etc.
 *   @param {function} onUploadComplete - Callback with {url, public_id, ...} on success
 *   @param {function} onError - Optional error callback
 *   @param {string} label - Display label (default: "Upload File")
 *   @param {string} accept - HTML accept attribute (default: auto-detected from type)
 *   @param {boolean} showPreview - Show image preview after upload (default: true for images)
 *   @param {string} existingUrl - Pre-existing URL to show as current file
 *   @param {boolean} compact - Compact mode for inline use
 */
export default function FileUpload({
  type = 'image',
  category = 'photos',
  onUploadComplete,
  onError,
  label,
  accept,
  showPreview = true,
  existingUrl,
  compact = false,
}) {
  const { upload, uploading, progress, error, reset } = useUpload();
  const fileInputRef = useRef(null);
  const [preview, setPreview] = useState(existingUrl || null);
  const [dragActive, setDragActive] = useState(false);
  const [uploadedData, setUploadedData] = useState(null);

  // Auto-detect accept types
  const acceptTypes = accept || {
    image: 'image/jpeg,image/png,image/webp,image/gif',
    document: 'application/pdf,image/jpeg,image/png',
    video: 'video/mp4,video/webm,video/quicktime',
  }[type];

  const displayLabel = label || {
    image: 'Upload Image',
    document: 'Upload Document',
    video: 'Upload Video',
  }[type];

  const maxSizeLabel = {
    image: '5 MB',
    document: '10 MB',
    video: '50 MB',
  }[type];

  const handleFile = async (file) => {
    if (!file) return;

    reset();

    // Preview for images
    if (type === 'image' && showPreview) {
      const reader = new FileReader();
      reader.onloadend = () => setPreview(reader.result);
      reader.readAsDataURL(file);
    }

    try {
      const result = await upload(file, type, category);
      setUploadedData(result);
      if (type === 'image' && showPreview) {
        setPreview(result.preview_url || result.url);
      }
      onUploadComplete?.(result);
    } catch (err) {
      onError?.(err.message);
    }
  };

  const handleInputChange = (e) => {
    handleFile(e.target.files?.[0]);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    handleFile(e.dataTransfer.files?.[0]);
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    setDragActive(true);
  };

  const handleDragLeave = () => {
    setDragActive(false);
  };

  if (compact) {
    return (
      <div className="file-upload-compact">
        <input
          ref={fileInputRef}
          type="file"
          accept={acceptTypes}
          onChange={handleInputChange}
          style={{ display: 'none' }}
        />
        <button
          type="button"
          className="btn btn-outline btn-sm"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            padding: '6px 12px',
            fontSize: '13px',
            borderRadius: '6px',
            border: '1px solid var(--border-color, #e2e8f0)',
            background: 'transparent',
            cursor: uploading ? 'not-allowed' : 'pointer',
            color: 'var(--text-secondary, #64748b)',
            transition: 'all 0.2s',
          }}
        >
          {uploading ? (
            <>
              <span className="upload-spinner" /> {progress}%
            </>
          ) : (
            <>📎 {displayLabel}</>
          )}
        </button>
        {preview && type === 'image' && (
          <img
            src={preview}
            alt="Preview"
            style={{
              width: 32,
              height: 32,
              borderRadius: 4,
              objectFit: 'cover',
              marginLeft: 8,
              verticalAlign: 'middle',
            }}
          />
        )}
        {error && <span style={{ color: '#ef4444', fontSize: '12px', marginLeft: 8 }}>{error}</span>}

        <style>{`
          .upload-spinner {
            width: 14px; height: 14px;
            border: 2px solid #e2e8f0;
            border-top-color: #3b82f6;
            border-radius: 50%;
            animation: spin 0.6s linear infinite;
          }
          @keyframes spin { to { transform: rotate(360deg); } }
        `}</style>
      </div>
    );
  }

  return (
    <div className="file-upload-wrapper">
      <input
        ref={fileInputRef}
        type="file"
        accept={acceptTypes}
        onChange={handleInputChange}
        style={{ display: 'none' }}
      />

      <div
        className={`file-upload-zone ${dragActive ? 'drag-active' : ''} ${uploading ? 'uploading' : ''}`}
        onClick={() => !uploading && fileInputRef.current?.click()}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        role="button"
        tabIndex={0}
        style={{
          border: `2px dashed ${dragActive ? '#3b82f6' : error ? '#ef4444' : '#cbd5e1'}`,
          borderRadius: '12px',
          padding: preview ? '12px' : '32px 24px',
          textAlign: 'center',
          cursor: uploading ? 'not-allowed' : 'pointer',
          background: dragActive ? 'rgba(59, 130, 246, 0.05)' : 'rgba(248, 250, 252, 0.5)',
          transition: 'all 0.2s ease',
          position: 'relative',
          overflow: 'hidden',
        }}
      >
        {/* Progress bar overlay */}
        {uploading && (
          <div
            style={{
              position: 'absolute',
              bottom: 0,
              left: 0,
              height: '4px',
              width: `${progress}%`,
              background: 'linear-gradient(90deg, #3b82f6, #8b5cf6)',
              borderRadius: '0 2px 0 0',
              transition: 'width 0.3s ease',
            }}
          />
        )}

        {/* Image preview */}
        {preview && type === 'image' && showPreview ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
            <img
              src={preview}
              alt="Upload preview"
              style={{
                maxWidth: '200px',
                maxHeight: '160px',
                borderRadius: '8px',
                objectFit: 'cover',
                boxShadow: '0 2px 8px rgba(0,0,0,0.1)',
              }}
            />
            <span style={{ fontSize: '13px', color: '#64748b' }}>
              {uploading ? `Uploading... ${progress}%` : 'Click or drag to replace'}
            </span>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '8px' }}>
            <div style={{ fontSize: '36px', lineHeight: 1 }}>
              {type === 'image' ? '🖼️' : type === 'video' ? '🎬' : '📄'}
            </div>
            <div style={{ fontSize: '15px', fontWeight: 500, color: '#334155' }}>
              {uploading ? `Uploading... ${progress}%` : displayLabel}
            </div>
            <div style={{ fontSize: '13px', color: '#94a3b8' }}>
              {uploading
                ? 'Please wait...'
                : `Drag and drop or click to browse • Max ${maxSizeLabel}`}
            </div>
          </div>
        )}
      </div>

      {/* Error message */}
      {error && (
        <div style={{
          marginTop: '8px',
          padding: '8px 12px',
          background: '#fef2f2',
          border: '1px solid #fecaca',
          borderRadius: '8px',
          fontSize: '13px',
          color: '#dc2626',
        }}>
          ⚠️ {error}
        </div>
      )}

      {/* Upload success info */}
      {uploadedData && !error && !uploading && (
        <div style={{
          marginTop: '8px',
          padding: '8px 12px',
          background: '#f0fdf4',
          border: '1px solid #bbf7d0',
          borderRadius: '8px',
          fontSize: '13px',
          color: '#16a34a',
          display: 'flex',
          alignItems: 'center',
          gap: '6px',
        }}>
          ✅ Uploaded successfully
          {uploadedData.bytes && (
            <span style={{ color: '#64748b', marginLeft: 'auto' }}>
              {(uploadedData.bytes / 1024).toFixed(0)} KB
            </span>
          )}
        </div>
      )}
    </div>
  );
}
