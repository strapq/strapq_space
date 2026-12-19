import { useState, useCallback } from 'react';
import axios from 'axios';
import { compressImage } from '@/lib/imageCompress';

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

/**
 * useUpload — Shared file upload hook (Cloudflare R2 in production, local disk in dev).
 *
 * Every upload returns:
 *   url          → the value to SAVE (public URL, or "private:<key>" for identity documents)
 *   preview_url  → a URL you can display right now (short-lived for private documents)
 *   access       → "public" | "private"
 *
 * Supports two upload modes:
 * 1. Server-side: File → our backend → storage (simple; backend validates type/size)
 * 2. Direct:      presigned PUT straight to storage (faster for large files, e.g. videos)
 *
 * Usage:
 *   const { upload, uploadDirect, getSignedUrl, uploading, progress, error } = useUpload();
 *   const result = await upload(file, 'document', 'nin');
 *   save(result.url);                 // persist this
 *   <img src={result.preview_url} />  // display this
 */
export function useUpload() {
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState(null);

  const fail = (err, fallback) => {
    const message = err.response?.data?.detail || err.response?.data?.error?.message || err.message || fallback;
    setError(typeof message === 'string' ? message : fallback);
    throw new Error(typeof message === 'string' ? message : fallback);
  };

  /**
   * Server-side upload — file goes through our backend.
   *
   * @param {File} file
   * @param {'image'|'document'|'video'} type
   * @param {string} category - photos, logos, vehicles, nin, licences, cac, selfies, vehicle_papers, ...
   * @param {'camera'|'upload'} capture - 'camera' only for frames from <CameraCapture> (camera-only fields)
   */
  const upload = useCallback(async (file, type = 'image', category = 'photos', capture = 'upload') => {
    setUploading(true);
    setProgress(0);
    setError(null);

    try {
      // Photos are resized / converted to JPEG first (phone shots are large or HEIC)
      const body = file?.type?.startsWith('image/') ? await compressImage(file) : file;
      const formData = new FormData();
      formData.append('file', body);
      formData.append('category', category);
      formData.append('capture', capture);

      const response = await axios.post(`${API}/uploads/${type}`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress: (e) => {
          if (e.total) setProgress(Math.round((e.loaded / e.total) * 100));
        },
      });

      setProgress(100);
      return response.data;
    } catch (err) {
      return fail(err, 'Upload failed');
    } finally {
      setUploading(false);
    }
  }, []);

  /**
   * Direct upload — browser PUTs the file straight to storage using a presigned URL.
   *
   * @param {File} file
   * @param {string} category
   */
  const uploadDirect = useCallback(async (file, category = 'photos') => {
    setUploading(true);
    setProgress(0);
    setError(null);

    try {
      // Step 1: ask our backend for a presigned upload URL
      const { data: params } = await axios.post(`${API}/uploads/presigned`, {
        category,
        filename: file.name,
        content_type: file.type || 'application/octet-stream',
        size: file.size,
      });

      // Step 2: PUT the raw bytes to storage (no Authorization header — URL is self-authorising)
      await axios.put(params.upload_url, file, {
        headers: params.headers,
        transformRequest: [(data, headers) => {
          delete headers.Authorization;
          delete headers.common?.Authorization;
          return data;
        }],
        onUploadProgress: (e) => {
          if (e.total) setProgress(Math.round((e.loaded / e.total) * 100));
        },
      });

      setProgress(100);
      let previewUrl = params.access === 'public' ? params.url : null;
      if (!previewUrl) {
        const { data } = await axios.post(`${API}/uploads/signed-url?public_id=${encodeURIComponent(params.url)}`);
        previewUrl = data.signed_url;
      }
      return {
        url: params.url,
        public_id: params.url,
        preview_url: previewUrl,
        key: params.key,
        access: params.access,
        bytes: file.size,
        content_type: file.type,
      };
    } catch (err) {
      return fail(err, 'Upload failed');
    } finally {
      setUploading(false);
    }
  }, []);

  /**
   * Delete a previously uploaded file (your own files only).
   * @param {string} ref - the `url` returned at upload time
   */
  const deleteUpload = useCallback(async (ref) => {
    try {
      await axios.delete(`${API}/uploads?public_id=${encodeURIComponent(ref)}`);
      return true;
    } catch (err) {
      setError(err.response?.data?.detail || 'Delete failed');
      return false;
    }
  }, []);

  /**
   * Get a short-lived URL to view a private file (NIN, selfie, licence...).
   * Public URLs are returned unchanged.
   * @param {string} ref - the stored `url`
   */
  const getSignedUrl = useCallback(async (ref) => {
    if (!ref) return null;
    if (!ref.startsWith('private:')) return ref;
    try {
      const { data } = await axios.post(`${API}/uploads/signed-url?public_id=${encodeURIComponent(ref)}`);
      return data.signed_url;
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to get access URL');
      return null;
    }
  }, []);

  const reset = useCallback(() => {
    setUploading(false);
    setProgress(0);
    setError(null);
  }, []);

  return {
    upload,
    uploadDirect,
    deleteUpload,
    getSignedUrl,
    uploading,
    progress,
    error,
    reset,
  };
}
