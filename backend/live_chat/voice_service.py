"""Voice service for STT and TTS functionality.

This module provides speech-to-text (STT) and text-to-speech (TTS) services
using Google Cloud Speech-to-Text API for STT and Google Cloud Text-to-Speech for TTS.
"""

from __future__ import annotations

import base64
import io
import math
import struct
import uuid
import wave
import os
import json
import urllib.request
import urllib.error
import subprocess
import tempfile
import re
from typing import Any, Dict, Optional

_DEFAULT_SAMPLE_RATE = 16_000
_DEFAULT_AMPLITUDE = 0.3


def _estimate_wav_duration(data: bytes) -> Optional[float]:
    """Estimate WAV file duration from raw bytes."""
    try:
        with wave.open(io.BytesIO(data), "rb") as wav_file:
            frames = wav_file.getnframes()
            frame_rate = wav_file.getframerate() or _DEFAULT_SAMPLE_RATE
            if frame_rate == 0:
                return None
            return frames / float(frame_rate)
    except (wave.Error, Exception):
        return None


def _fallback_duration(byte_length: int, sample_rate: int = _DEFAULT_SAMPLE_RATE) -> float:
    """Fallback duration estimation based on byte length."""
    bytes_per_sample = 2  # 16-bit PCM assumption for rough estimate
    return max(byte_length / max(sample_rate * bytes_per_sample, 1), 0.0)


def _convert_audio_to_wav(audio_data: bytes, input_format: str = 'webm') -> bytes:
    """Convert audio data to LINEAR16 WAV format using ffmpeg.
    
    Args:
        audio_data: Raw audio bytes
        input_format: Input format (webm, opus, etc.)
    
    Returns:
        WAV audio bytes in LINEAR16 format
    """
    input_path = None
    output_path = None
    try:
        # Try using ffmpeg to convert audio
        with tempfile.NamedTemporaryFile(suffix=f'.{input_format}', delete=False) as input_file:
            input_file.write(audio_data)
            input_path = input_file.name
        
        with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as output_file:
            output_path = output_file.name
        
        # Use ffmpeg to convert to LINEAR16 WAV (16kHz, mono, 16-bit PCM)
        # OPTIMIZED for MULTILINGUAL recognition - preserve all audio frequencies
        # For multilingual support, we need to preserve more frequency range
        result = subprocess.run([
            'ffmpeg',
            '-i', input_path,
            '-ar', '16000',      # Sample rate: 16kHz (Google Cloud Speech-to-Text standard)
            '-ac', '1',          # Mono channel
            '-acodec', 'pcm_s16le',  # 16-bit PCM little-endian (LINEAR16)
            # Audio filtering optimized for multilingual:
            # - highpass: Remove very low-frequency noise (but keep speech frequencies)
            # - lowpass: Keep more high frequencies for better multilingual recognition (10kHz instead of 8kHz)
            # - volume: Moderate boost for clarity
            '-af', 'highpass=f=60,lowpass=f=10000,volume=1.8',
            '-sample_fmt', 's16',  # Ensure 16-bit sample format
            '-y',                # Overwrite output file
            output_path
        ], check=True, capture_output=True, timeout=30)
        
        # Read converted WAV file
        with open(output_path, 'rb') as f:
            wav_data = f.read()
        
        if len(wav_data) == 0:
            raise Exception("Converted WAV file is empty")
        
        return wav_data
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode('utf-8', errors='ignore') if e.stderr else str(e)
        raise Exception(f"ffmpeg conversion failed: {error_msg}")
    except FileNotFoundError:
        raise Exception("ffmpeg not found. Please install ffmpeg: 'brew install ffmpeg' (macOS) or 'apt-get install ffmpeg' (Linux)")
    except Exception as e:
        raise Exception(f"Audio conversion error: {str(e)}")
    finally:
        # Clean up temp files
        if input_path:
            try:
                os.unlink(input_path)
            except:
                pass
        if output_path:
            try:
                os.unlink(output_path)
            except:
                pass


def transcribe_audio_from_base64(
    audio_base64: str,
    *,
    language: Optional[str] = None,
    hints: Optional[str] = None,
) -> Dict[str, Any]:
    """Transcribe audio from base64-encoded audio data using Google Cloud Speech-to-Text API.
    
    Args:
        audio_base64: Base64-encoded audio data (can be WebM, Opus, or WAV)
        language: Optional language code (e.g., 'en', 'hi', 'te', 'ta')
        hints: Optional text hints for transcription
    
    Returns:
        Dictionary with transcript_id, text, confidence, language, duration_seconds
    """
    transcript_id = str(uuid.uuid4())
    
    try:
        # Decode base64 audio
        audio_data = base64.b64decode(audio_base64)
    except Exception as e:
        return {
            "error": "invalid_audio",
            "message": f"Failed to decode base64 audio: {str(e)}"
        }
    
    # Detect audio format
    is_wav = audio_data.startswith(b'RIFF') and b'WAVE' in audio_data[:12]
    audio_bytes = audio_data
    
    # Convert to WAV if needed
    if not is_wav:
        try:
            if audio_data.startswith(b'\x1aE\xdf\xa3') or b'webm' in audio_data[:20].lower():
                input_format = 'webm'
            elif audio_data.startswith(b'OpusHead') or b'opus' in audio_data[:20].lower():
                input_format = 'opus'
            else:
                input_format = 'webm'
            
            audio_bytes = _convert_audio_to_wav(audio_data, input_format)
            is_wav = True
        except Exception as e:
            return {
                "error": "audio_conversion_failed",
                "message": f"Failed to convert audio: {str(e)}. Please ensure ffmpeg is installed."
            }
    
    duration = _estimate_wav_duration(audio_bytes)
    if duration is None:
        duration = _fallback_duration(len(audio_bytes))
    
    # Get Google Cloud API key
    api_key = os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY')
    if not api_key:
        return {
            "error": "api_key_missing",
            "message": "Google API key not found. Please set GOOGLE_API_KEY environment variable."
        }
    
    # Log audio info for debugging - CRITICAL
    try:
        from flask import current_app
        current_app.logger.info(
            f"🎤 Google Cloud STT request: "
            f"audio_size={len(audio_bytes)} bytes ({len(audio_bytes)/1024:.2f} KB), "
            f"duration={duration:.2f}s, "
            f"language={language or 'auto'}, "
            f"is_wav={is_wav}"
        )
        if duration < 0.5:
            current_app.logger.warning("⚠️ Audio duration is very short - might be incomplete!")
        if len(audio_bytes) < 1000:
            current_app.logger.warning("⚠️ Audio file is very small - might be corrupted!")
    except:
        pass
    
    # Ensure WAV format for Google Cloud Speech-to-Text
    wav_data = audio_bytes if is_wav else _convert_audio_to_wav(audio_bytes, 'webm')
    wav_base64 = base64.b64encode(wav_data).decode('utf-8')
    
    # Map language codes to Google Cloud Speech-to-Text language codes
    # Support all languages: English, Hindi, Telugu, Tamil
    lang_map = {
        'en': 'en-US',
        'hi': 'hi-IN',
        'te': 'te-IN',
        'ta': 'ta-IN',
    }
    
    # OPTIMAL CONFIGURATION for MULTILINGUAL recognition
    # CRITICAL: For best multilingual support, we need to configure properly
    # Google Cloud Speech-to-Text supports multilingual via alternativeLanguageCodes
    config = {
        "encoding": "LINEAR16",
        "sampleRateHertz": _DEFAULT_SAMPLE_RATE,
        # MULTILINGUAL SETUP: Always include ALL languages for best recognition
        # Primary language (default to English, but will auto-detect)
        "languageCode": "en-US",
        # CRITICAL: Include ALL alternative languages for multilingual support
        # This allows the API to detect and transcribe in ANY of these languages
        "alternativeLanguageCodes": ["hi-IN", "te-IN", "ta-IN"],
        "enableAutomaticPunctuation": True,
        "useEnhanced": True,  # Enhanced models for better accuracy
        "model": "latest_long",  # Long-form model for complete sentences
        "enableWordTimeOffsets": False,
        "enableSpokenPunctuation": False,
        "enableSpokenEmojis": False,
        "enableWordConfidence": True,
    }
    
    # If specific language is requested, set it as primary but KEEP all alternatives
    # This ensures multilingual support even when a language is specified
    if language:
        language_code = lang_map.get(language.lower(), language)
        config["languageCode"] = language_code
        # CRITICAL: Keep ALL languages as alternatives for multilingual support
        # Don't remove other languages - this enables code-switching and better recognition
        all_languages = ["en-US", "hi-IN", "te-IN", "ta-IN"]
        # Remove the primary language from alternatives list
        config["alternativeLanguageCodes"] = [lang for lang in all_languages if lang != language_code]
    
    # Add hints if provided - helps with domain-specific recognition
    if hints:
        hint_phrases = [h.strip() for h in str(hints).split(',') if h.strip()]
        if hint_phrases:
            config["speechContexts"] = [{"phrases": hint_phrases}]
    
    # Add common phrases for all languages to improve recognition
    # These help with common customer service phrases across languages
    common_phrases = [
        # English
        "type your message", "press enter", "customer service", "order status", "refund", "cancellation",
        # Hindi
        "मदद", "समस्या", "आदेश", "रद्द", "वापसी",
        # Telugu
        "సహాయం", "సమస్య", "ఆర్డర్", "రద్దు", "వాపసు",
        # Tamil
        "உதவி", "பிரச்சினை", "ஆர்டர்", "ரத்து", "திரும்ப"
    ]
    
    # Merge with existing speech contexts if any
    if "speechContexts" in config:
        config["speechContexts"][0]["phrases"].extend(common_phrases)
    else:
        config["speechContexts"] = [{"phrases": common_phrases}]
    
    # Call Google Cloud Speech-to-Text REST API
    try:
        request_payload = {
            "config": config,
            "audio": {"content": wav_base64}
        }
        
        # Log request details (without full audio data)
        try:
            from flask import current_app
            config_copy = config.copy()
            if 'speechContexts' in config_copy:
                config_copy['speechContexts'] = [{"phrases": ["..."]}]  # Don't log all phrases
            current_app.logger.debug(f"Google Cloud STT config: {json.dumps(config_copy, indent=2)}")
            current_app.logger.debug(f"Audio base64 length: {len(wav_base64)} chars")
        except:
            pass
        
        url = f"https://speech.googleapis.com/v1/speech:recognize?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(request_payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        
        with urllib.request.urlopen(req, timeout=30) as response:
            response_text = response.read().decode('utf-8')
            result_data = json.loads(response_text)
            
            # Log the raw response for debugging
            try:
                from flask import current_app
                current_app.logger.debug(f"Google Cloud STT raw response: {json.dumps(result_data, indent=2)}")
            except:
                pass
            
            # CRITICAL: Extract ALL results and combine them for COMPLETE transcription
            # Each result in the 'results' array represents a segment of the audio
            # We MUST combine ALL segments to get the complete transcription
            if result_data.get('results'):
                all_text_parts = []
                all_alternatives = []  # Collect all alternatives for better accuracy
                best_confidence = 0.0
                detected_language = language or "auto"
                
                # Process ALL results - each result is a segment/chunk of the audio
                # CRITICAL: Google Cloud Speech-to-Text returns multiple results for long audio
                # Each result represents a time segment - we MUST combine ALL of them
                for idx, result in enumerate(result_data.get('results', [])):
                    if result.get('alternatives'):
                        # Get the BEST alternative (first one) for each segment
                        # The first alternative is usually the most accurate
                        best_alternative = result['alternatives'][0]
                        transcript = best_alternative.get('transcript', '').strip()
                        conf = best_alternative.get('confidence', 0.0)
                        
                        if transcript:
                            # CRITICAL: Add EVERY segment transcript
                            # These are different parts of the audio, not duplicates
                            all_text_parts.append(transcript)
                            
                            if conf > best_confidence:
                                best_confidence = conf
                            
                            # Log each segment for debugging
                            try:
                                from flask import current_app
                                current_app.logger.info(f"📝 STT segment {idx+1}/{len(result_data.get('results', []))}: '{transcript}' (confidence: {conf:.2f})")
                            except:
                                pass
                        else:
                            # Log empty segments
                            try:
                                from flask import current_app
                                current_app.logger.warning(f"⚠️ STT segment {idx+1} is empty!")
                            except:
                                pass
                        
                        # Check for language detection in result
                        if 'languageCode' in result:
                            detected_language = result['languageCode']
                            try:
                                from flask import current_app
                                current_app.logger.info(f"🌐 Detected language in segment {idx+1}: {detected_language}")
                            except:
                                pass
                
                # CRITICAL: Combine all transcripts to get COMPLETE sentence
                # Join with space to preserve word boundaries
                # DO NOT remove words - we need ALL words for complete transcription
                combined_text = ' '.join(all_text_parts).strip()
                
                # IMPORTANT: Don't remove duplicates aggressively
                # Only remove if the EXACT same word appears consecutively multiple times (3+)
                # This preserves complete sentences while removing obvious errors
                words = combined_text.split()
                if len(words) > 0:
                    cleaned_words = [words[0]]  # Always keep first word
                    consecutive_count = 1
                    for i in range(1, len(words)):
                        current_word = words[i]
                        prev_word = words[i-1] if i > 0 else None
                        
                        # Only skip if same word appears 3+ times consecutively (obvious error)
                        if current_word.lower() == (prev_word or '').lower():
                            consecutive_count += 1
                            if consecutive_count < 3:  # Allow up to 2 consecutive duplicates
                                cleaned_words.append(current_word)
                            # Skip if 3+ consecutive duplicates
                        else:
                            consecutive_count = 1
                            cleaned_words.append(current_word)
                    
                    combined_text = ' '.join(cleaned_words).strip()
                else:
                    combined_text = combined_text.strip()
                
                # Map detected language back to our codes
                if detected_language and detected_language != "auto":
                    reverse_lang_map = {
                        'en-US': 'en',
                        'hi-IN': 'hi',
                        'te-IN': 'te',
                        'ta-IN': 'ta',
                    }
                    detected_language = reverse_lang_map.get(detected_language, detected_language)
                
                # Log for debugging - CRITICAL for troubleshooting
                try:
                    from flask import current_app
                    word_count = len(combined_text.split())
                    segment_count = len(all_text_parts)
                    current_app.logger.info(
                        f"✅ Google Cloud STT SUCCESS: '{combined_text}' "
                        f"(length: {len(combined_text)}, words: {word_count}, "
                        f"confidence: {best_confidence:.2f}, segments: {segment_count}, "
                        f"language: {detected_language}, duration: {duration:.2f}s)"
                    )
                    
                    # Log each segment for debugging
                    if segment_count > 0:
                        current_app.logger.debug(f"Segments combined: {all_text_parts}")
                    
                    if len(combined_text) < 10:
                        current_app.logger.warning(f"⚠️ Transcription seems very short - might be incomplete!")
                    if word_count < 3:
                        current_app.logger.warning(f"⚠️ Very few words detected - audio might be incomplete or unclear!")
                    if segment_count == 0:
                        current_app.logger.error(f"❌ No segments found - transcription failed!")
                except:
                    pass
                
                if combined_text:
                    return {
                        "transcript_id": transcript_id,
                        "text": combined_text,
                        "confidence": float(best_confidence) if best_confidence > 0 else 0.9,
                        "language": detected_language,
                        "detected_language": detected_language,
                        "duration_seconds": round(duration, 2),
                    }
            
            # No results found - log for debugging
            try:
                from flask import current_app
                current_app.logger.warning(f"⚠️ Google Cloud STT: No results returned. Response: {json.dumps(result_data)}")
            except:
                pass
            
            return {
                "transcript_id": transcript_id,
                "text": "",
                "confidence": 0.0,
                "language": language or "auto",
                "detected_language": language or "auto",
                "duration_seconds": round(duration, 2),
                "error": "no_speech_detected",
                "message": "No speech detected in audio. Please try speaking more clearly."
            }
            
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8') if hasattr(e, 'read') else str(e)
        error_code = e.code if hasattr(e, 'code') else 'unknown'
        try:
            from flask import current_app
            current_app.logger.error(f"❌ Google Cloud Speech-to-Text API HTTP error (code {error_code}): {error_body}")
            # Try to parse error details
            try:
                error_json = json.loads(error_body)
                error_msg = error_json.get('error', {}).get('message', error_body)
                current_app.logger.error(f"Error details: {error_msg}")
            except:
                pass
        except:
            import sys
            print(f"❌ Google Cloud STT HTTP error (code {error_code}): {error_body}", file=sys.stderr)
        
        return {
            "transcript_id": transcript_id,
            "text": "",
            "confidence": 0.0,
            "language": language or "auto",
            "duration_seconds": round(duration, 2),
            "error": "google_api_error",
            "message": f"Google Speech-to-Text API error (HTTP {error_code}): {error_body[:200]}"
        }
    except Exception as e:
        error_msg = str(e)
        error_type = type(e).__name__
        try:
            from flask import current_app
            current_app.logger.error(f"❌ Google Cloud Speech-to-Text API error ({error_type}): {error_msg}")
        except:
            import sys
            print(f"❌ Google Cloud STT FAILED ({error_type}): {error_msg}", file=sys.stderr)
        
        return {
            "transcript_id": transcript_id,
            "text": "",
            "confidence": 0.0,
            "language": language or "auto",
            "duration_seconds": round(duration, 2),
            "error": "stt_error",
            "message": f"Speech-to-Text failed: {error_msg}"
        }


def _generate_tone(duration_seconds: float, frequency: float = 440.0) -> bytes:
    """Generate a simple tone as WAV audio bytes.
    
    Args:
        duration_seconds: Duration of the tone in seconds
        frequency: Frequency in Hz (default: 440Hz = A4 note)
    
    Returns:
        WAV audio bytes
    """
    sample_rate = _DEFAULT_SAMPLE_RATE
    total_samples = int(sample_rate * duration_seconds)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)  # 16-bit samples
        wav_file.setframerate(sample_rate)
        samples = bytearray()
        for index in range(total_samples):
            sample = _DEFAULT_AMPLITUDE * math.sin(2 * math.pi * frequency * index / sample_rate)
            samples.extend(struct.pack("<h", int(sample * 32767)))
        wav_file.writeframes(bytes(samples))
    return buffer.getvalue()


def synthesize_speech_to_base64(
    text: str,
    *,
    language: Optional[str] = None,
    voice: Optional[str] = None,
) -> Dict[str, Any]:
    """Synthesize speech from text and return base64-encoded audio using Google Cloud Text-to-Speech API.
    
    Args:
        text: Text to synthesize
        language: Optional language code (e.g., 'en', 'hi', 'te', 'ta')
        voice: Optional voice identifier
    
    Returns:
        Dictionary with audio_base64, content_type, sample_rate, duration_seconds, voice
    """
    sanitized = text.strip() or "placeholder"
    if not sanitized:
        return {
            "error": "empty_text",
            "message": "Text to synthesize cannot be empty"
        }
    
    # Get API key from environment
    api_key = os.getenv('GOOGLE_API_KEY') or os.getenv('GEMINI_API_KEY')
    if not api_key:
        return {
            "error": "api_key_missing",
            "message": "Google API key not found. Please set GOOGLE_API_KEY environment variable."
        }
    
    # Map language codes to Google Cloud TTS language codes and voice names
    lang_voice_map = {
        'en': {'language_code': 'en-US', 'voice_name': 'en-US-Standard-F'},
        'hi': {'language_code': 'hi-IN', 'voice_name': 'hi-IN-Standard-A'},
        'te': {'language_code': 'te-IN', 'voice_name': 'te-IN-Standard-A'},
        'ta': {'language_code': 'ta-IN', 'voice_name': 'ta-IN-Standard-A'},
    }
    
    lang_code = (language or 'en').lower()
    voice_config = lang_voice_map.get(lang_code, lang_voice_map['en'])
    
    # Use provided voice or default for language
    voice_name = voice or voice_config['voice_name']
    
    try:
        # Prepare request payload for Google Cloud Text-to-Speech API
        request_payload = {
            "input": {
                "text": sanitized
            },
            "voice": {
                "languageCode": voice_config['language_code'],
                "name": voice_name,
                "ssmlGender": "FEMALE"
            },
            "audioConfig": {
                "audioEncoding": "LINEAR16",
                "sampleRateHertz": 24000,
                "speakingRate": 1.0,
                "pitch": 0.0,
                "volumeGainDb": 0.0
            }
        }
        
        # Call Google Cloud Text-to-Speech REST API
        url = f"https://texttospeech.googleapis.com/v1/text:synthesize?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(request_payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        
        with urllib.request.urlopen(req) as response:
            result_data = json.loads(response.read().decode('utf-8'))
            
            if 'audioContent' in result_data:
                audio_b64 = result_data['audioContent']
                # Decode to get audio bytes for duration estimation
                audio_bytes = base64.b64decode(audio_b64)
                duration = _estimate_wav_duration(audio_bytes)
                if duration is None:
                    duration = _fallback_duration(len(audio_bytes), 24000)
                
                return {
                    "audio_base64": audio_b64,
                    "content_type": "audio/wav",
                    "sample_rate": 24000,
                    "duration_seconds": round(duration, 2),
                    "voice": voice_name,
                    "language": language or "en",
                }
            else:
                return {
                    "error": "tts_api_error",
                    "message": "Google Text-to-Speech API did not return audio content"
                }
                
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8') if hasattr(e, 'read') else str(e)
        return {
            "error": "tts_api_error",
            "message": f"Google Text-to-Speech API HTTP error: {error_body}"
        }
    except Exception as e:
        return {
            "error": "tts_api_error",
            "message": f"Google Text-to-Speech API error: {str(e)}"
        }


__all__ = ["transcribe_audio_from_base64", "synthesize_speech_to_base64"]
