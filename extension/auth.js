const BACKEND_URL = 'http://localhost:8000';

class Auth {
  constructor() {
    this.user = null;
    this.session = null;
  }

  async init() {
    const stored = await chrome.storage.local.get(['authSession', 'authUser']);
    if (stored.authSession && stored.authUser) {
      this.session = stored.authSession;
      this.user = stored.authUser;
      return true;
    }
    return false;
  }

  async signUp(email, password) {
    const resp = await fetch(`${BACKEND_URL}/api/auth/signup`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || 'Sign up failed');
    }

    const data = await resp.json();
    await this._saveSession(data);
    return data;
  }

  async signIn(email, password) {
    const resp = await fetch(`${BACKEND_URL}/api/auth/signin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    if (!resp.ok) {
      const err = await resp.json();
      throw new Error(err.detail || 'Sign in failed');
    }

    const data = await resp.json();
    await this._saveSession(data);
    return data;
  }

  async signOut() {
    await chrome.storage.local.remove(['authSession', 'authUser']);
    this.user = null;
    this.session = null;
  }

  async _saveSession(data) {
    this.session = data.token;
    this.user = data.user;
    await chrome.storage.local.set({
      authSession: data.token,
      authUser: data.user,
    });
  }

  getUserId() {
    return this.user?.id || null;
  }

  isAuthenticated() {
    return !!this.session;
  }
}

// Singleton
const auth = new Auth();
export default auth;
