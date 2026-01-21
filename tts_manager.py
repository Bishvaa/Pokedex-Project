import pyttsx3
import threading
import queue
import platform
import sys
import re

class TTSManager:
    def __init__(self):
        self.queue = queue.Queue()
        self.current_id = 0
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def speak(self, text):
        """Encapsulated method to queue text to be spoken."""
        # Increment ID to invalidate previous tasks
        with self.lock:
            self.current_id += 1
            generated_id = self.current_id

        # Clear previous queue items to "interrupt" logically
        with self.queue.mutex:
            self.queue.queue.clear()
        
        self.queue.put((generated_id, text))

    def _worker(self):
        """
        Worker loop that initializes the engine in its own thread.
        This is crucial for pyttsx3 stability, especially on Windows.
        """
        # On Windows, we might need to initialize COM
        if platform.system() == "Windows":
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except ImportError:
                pass

        while True:
            item = self.queue.get()
            if item is None: break

            gen_id, text = item

            # Check if already interrupted before starting
            with self.lock:
                if gen_id != self.current_id:
                    self.queue.task_done()
                    continue

            try:
                # Re-initialize engine per speech to prevent event loop hangs
                engine = pyttsx3.init()
                
                # Zira/Robotic voice setup
                try:
                    voices = engine.getProperty('voices')
                    voice_id = None
                    for v in voices:
                        if "zira" in v.name.lower():
                            voice_id = v.id
                            break
                    if not voice_id and voices: voice_id = voices[0].id
                    if voice_id: engine.setProperty('voice', voice_id)
                except: pass
                
                engine.setProperty('rate', 165)

                engine.setProperty('rate', 165)

                # Connect callback for interruption
                def on_word(name, location, length):
                    with self.lock:
                        if self.current_id != gen_id:
                            engine.stop()
                
                engine.connect('started-word', on_word)

                print(f"TTS Speaking: {text[:30]}...", file=sys.stderr)
                engine.say(text)
                engine.runAndWait()

                engine.stop()
                del engine
            except Exception as e:
                print(f"TTS Speech Error: {e}", file=sys.stderr)
            finally:
                self.queue.task_done()

        # Cleanup
        if platform.system() == "Windows":
            try:
                import pythoncom
                pythoncom.CoUninitialize()
            except:
                pass

    def stop(self):
        """Stops the worker thread safely."""
        self.queue.put(None)
