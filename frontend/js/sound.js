// =============================================
// Sound Notification System
// =============================================

class SoundManager {
    constructor() {
        this.audioContext = null;
        this.isMuted = localStorage.getItem('soundMuted') === 'true';
        this.hasPermission = false;
        this.initAudioContext();
    }

    initAudioContext() {
        try {
            const AudioContext = window.AudioContext || window.webkitAudioContext;
            this.audioContext = new AudioContext();
        } catch (e) {
            console.warn("Web Audio API not supported");
        }
    }

    /**
     * Play a simple beep sound using Web Audio API (no file needed)
     * Frequency and duration can be customized
     */
    playBeep(frequency = 800, duration = 500, volume = 0.3) {
        if (this.isMuted || !this.audioContext) return;

        try {
            const ctx = this.audioContext;
            const oscillator = ctx.createOscillator();
            const gainNode = ctx.createGain();

            oscillator.connect(gainNode);
            gainNode.connect(ctx.destination);

            oscillator.frequency.value = frequency;
            oscillator.type = "sine";

            gainNode.gain.setValueAtTime(volume, ctx.currentTime);
            gainNode.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + duration / 1000);

            oscillator.start(ctx.currentTime);
            oscillator.stop(ctx.currentTime + duration / 1000);
        } catch (e) {
            console.warn("Could not play beep:", e);
        }
    }

    /**
     * Play a notification sound (3 beeps with pauses)
     */
    playNotification() {
        if (this.isMuted || !this.audioContext) return;

        setTimeout(() => this.playBeep(800, 200, 0.3), 0);
        setTimeout(() => this.playBeep(800, 200, 0.3), 300);
        setTimeout(() => this.playBeep(1000, 300, 0.3), 600);
    }

    /**
     * Play success sound (ascending tones)
     */
    playSuccess() {
        if (this.isMuted || !this.audioContext) return;

        setTimeout(() => this.playBeep(500, 150, 0.2), 0);
        setTimeout(() => this.playBeep(700, 150, 0.2), 180);
        setTimeout(() => this.playBeep(900, 200, 0.3), 360);
    }

    /**
     * Play warning sound
     */
    playWarning() {
        if (this.isMuted || !this.audioContext) return;

        setTimeout(() => this.playBeep(600, 200, 0.3), 0);
        setTimeout(() => this.playBeep(600, 200, 0.3), 250);
    }

    /**
     * Toggle mute state
     */
    toggleMute() {
        this.isMuted = !this.isMuted;
        localStorage.setItem('soundMuted', this.isMuted);
        return this.isMuted;
    }

    /**
     * Set mute state
     */
    setMute(muted) {
        this.isMuted = muted;
        localStorage.setItem('soundMuted', muted);
    }

    /**
     * Get mute state
     */
    isSoundEnabled() {
        return !this.isMuted;
    }
}

// Initialize globally
const soundManager = new SoundManager();
