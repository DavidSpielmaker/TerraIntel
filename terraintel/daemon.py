"""Background daemon for continuous monitoring and auto-fetch."""

import os
import sys
import time
import signal
import logging
import atexit
import threading
from datetime import datetime, timedelta
from typing import Optional
import json

from .database import DatabaseManager
from .alert_engine import AlertEngine
from .alert_delivery import AlertDelivery
from .auto_manager import AutoManager


class TerraIntelDaemon:
    """Background daemon for continuous monitoring."""

    def __init__(self, db_path='terraintel.db', pidfile='/tmp/terraintel.pid',
                 logfile='/tmp/terraintel.log'):
        """Initialize daemon."""
        self.db_path = db_path
        self.pidfile = pidfile
        self.logfile = logfile
        self.running = False
        self.check_interval = 300  # 5 minutes
        self.fetch_interval = 3600  # 1 hour (fallback if scheduled time missed)
        self.scheduled_fetch_hour = 6  # 6 AM daily fetch
        self.last_fetch = None
        self.last_fetch_date = None  # Track date of last fetch

        # Setup logging
        logging.basicConfig(
            filename=logfile,
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)

    def daemonize(self):
        """Daemonize the process using double-fork method."""
        try:
            # First fork
            pid = os.fork()
            if pid > 0:
                sys.exit(0)
        except OSError as e:
            self.logger.error(f"Fork #1 failed: {e}")
            sys.exit(1)

        # Decouple from parent environment
        os.chdir('/')
        os.setsid()
        os.umask(0)

        # Second fork
        try:
            pid = os.fork()
            if pid > 0:
                sys.exit(0)
        except OSError as e:
            self.logger.error(f"Fork #2 failed: {e}")
            sys.exit(1)

        # Redirect standard file descriptors
        sys.stdout.flush()
        sys.stderr.flush()

        with open('/dev/null', 'r') as f:
            os.dup2(f.fileno(), sys.stdin.fileno())
        with open(self.logfile, 'a+') as f:
            os.dup2(f.fileno(), sys.stdout.fileno())
            os.dup2(f.fileno(), sys.stderr.fileno())

        # Write pidfile
        atexit.register(self.delpid)
        pid = str(os.getpid())
        with open(self.pidfile, 'w+') as f:
            f.write(f"{pid}\n")

    def delpid(self):
        """Remove the pidfile."""
        if os.path.exists(self.pidfile):
            os.remove(self.pidfile)

    def start(self, foreground=False):
        """Start the daemon."""
        # Check for a pidfile to see if the daemon already runs
        try:
            with open(self.pidfile, 'r') as pf:
                pid = int(pf.read().strip())

            # Check if process is actually running
            try:
                os.kill(pid, 0)
                self.logger.error(f"Daemon already running with PID {pid}")
                return False
            except OSError:
                # Process not running, remove stale pidfile
                os.remove(self.pidfile)
        except (IOError, ValueError):
            pass

        # Start the daemon
        if not foreground:
            self.daemonize()

        self.run()
        return True

    def stop(self):
        """Stop the daemon."""
        # Get the pid from the pidfile
        try:
            with open(self.pidfile, 'r') as pf:
                pid = int(pf.read().strip())
        except (IOError, ValueError):
            self.logger.error("Daemon not running (no pidfile)")
            return False

        # Try killing the daemon process
        try:
            while True:
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.1)
        except OSError as e:
            if os.path.exists(self.pidfile):
                os.remove(self.pidfile)
            return True

    def status(self) -> dict:
        """Get daemon status."""
        try:
            with open(self.pidfile, 'r') as pf:
                pid = int(pf.read().strip())

            # Check if process is running
            try:
                os.kill(pid, 0)
                return {
                    'running': True,
                    'pid': pid,
                    'logfile': self.logfile
                }
            except OSError:
                return {
                    'running': False,
                    'error': 'Stale pidfile (process not running)'
                }
        except (IOError, ValueError):
            return {
                'running': False,
                'error': 'Not running'
            }

    def run(self):
        """Main daemon loop."""
        self.running = True
        self.logger.info("TerraIntel daemon started")

        # Register signal handlers
        signal.signal(signal.SIGTERM, self._signal_handler)
        signal.signal(signal.SIGINT, self._signal_handler)

        while self.running:
            try:
                # Check if it's time to fetch new articles
                now = datetime.now()  # Use local time for scheduling
                now_utc = datetime.utcnow()
                today = now.date()

                # Check if we should do the scheduled 6 AM fetch
                should_fetch = False

                # Daily scheduled fetch at 6 AM (local time)
                if (now.hour == self.scheduled_fetch_hour and
                    self.last_fetch_date != today):
                    should_fetch = True
                    self.logger.info(f"Scheduled {self.scheduled_fetch_hour}:00 AM fetch triggered")

                # Fallback: fetch if missed the scheduled time and haven't fetched today
                elif (now.hour > self.scheduled_fetch_hour and
                      self.last_fetch_date != today):
                    should_fetch = True
                    self.logger.info(f"Missed scheduled fetch, running now")

                # Additional fallback: if no fetch in last fetch_interval seconds
                elif (self.last_fetch is None or
                      (now_utc - self.last_fetch).total_seconds() >= self.fetch_interval):
                    should_fetch = True
                    self.logger.info("Interval-based fetch triggered")

                if should_fetch:
                    self._auto_fetch()
                    self.last_fetch = now_utc
                    self.last_fetch_date = today

                # Check alerts
                self._check_alerts()

                # Sleep for check interval
                time.sleep(self.check_interval)

            except Exception as e:
                self.logger.error(f"Error in daemon loop: {e}", exc_info=True)
                time.sleep(60)  # Sleep for a minute on error

        self.logger.info("TerraIntel daemon stopped")

    def _signal_handler(self, signum, frame):
        """Handle termination signals."""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.running = False

    def _auto_fetch(self):
        """Automatically fetch new articles."""
        self.logger.info("Starting auto-fetch...")
        try:
            manager = AutoManager(self.db_path)
            stats = manager.auto_fetch_all_sources()

            total_fetched = sum(stats.values())
            self.logger.info(f"Auto-fetch completed: {total_fetched} new articles")

            # Send notification about fetch completion
            self._send_fetch_notification(total_fetched, stats)

            # Check if cleanup is needed
            if manager.should_cleanup():
                self.logger.info("Database size threshold reached, starting cleanup...")
                removed = manager.cleanup_old_articles()
                self.logger.info(f"Cleanup completed: {removed} articles removed")

        except Exception as e:
            self.logger.error(f"Auto-fetch failed: {e}", exc_info=True)
            self._send_error_notification(str(e))

    def _send_fetch_notification(self, total_fetched: int, stats: dict):
        """Send notification about completed fetch."""
        try:
            from .alert_delivery import AlertDelivery
            delivery = AlertDelivery()

            now = datetime.now()
            title = f"TerraIntel Daily Fetch Complete"

            # Build detailed message
            details = []
            for source, count in stats.items():
                if count > 0:
                    details.append(f"  • {source}: {count} articles")

            details_str = "\n".join(details) if details else "  No new articles"
            message = f"Fetched {total_fetched} new articles at {now.strftime('%I:%M %p')}\n\n{details_str}"

            # Use CLI delivery method for system notifications
            delivery._deliver_cli(title, message, [])
            self.logger.info("Fetch notification sent")

        except Exception as e:
            self.logger.error(f"Failed to send fetch notification: {e}")

    def _send_error_notification(self, error_msg: str):
        """Send notification about fetch error."""
        try:
            from .alert_delivery import AlertDelivery
            delivery = AlertDelivery()

            title = "TerraIntel Fetch Failed"
            message = f"Auto-fetch encountered an error:\n{error_msg}"

            delivery._deliver_cli(title, message, [])
            self.logger.info("Error notification sent")

        except Exception as e:
            self.logger.error(f"Failed to send error notification: {e}")

    def _check_alerts(self):
        """Check all enabled alerts."""
        self.logger.info("Checking alerts...")
        try:
            db = DatabaseManager(self.db_path)
            session = db.get_session()

            engine = AlertEngine(session)
            delivery = AlertDelivery()

            # Get all enabled alerts
            from .database import Alert, Article
            alerts = session.query(Alert).filter(Alert.enabled == True).all()

            for alert in alerts:
                result = engine.evaluate_alert(alert)

                if result['triggered']:
                    self.logger.info(f"Alert triggered: {alert.name}")

                    # Get article objects
                    articles = session.query(Article).filter(
                        Article.id.in_(result['matching_articles'])
                    ).all()

                    # Deliver alert
                    success, error = delivery.deliver(
                        alert.name,
                        result['trigger_reason'],
                        articles,
                        alert.delivery_method,
                        alert.delivery_config
                    )

                    # Record trigger
                    trigger = engine.record_trigger(
                        alert.id,
                        result['matching_articles'],
                        result['trigger_reason']
                    )

                    # Mark as delivered
                    engine.mark_delivered(trigger.id, success, error)

                    if success:
                        self.logger.info(f"Alert delivered successfully: {alert.name}")
                    else:
                        self.logger.error(f"Alert delivery failed: {alert.name} - {error}")

            session.close()

        except Exception as e:
            self.logger.error(f"Alert check failed: {e}", exc_info=True)

    def get_config(self) -> dict:
        """Get current daemon configuration."""
        return {
            'check_interval': self.check_interval,
            'fetch_interval': self.fetch_interval,
            'db_path': self.db_path,
            'pidfile': self.pidfile,
            'logfile': self.logfile
        }

    def set_config(self, check_interval: Optional[int] = None,
                   fetch_interval: Optional[int] = None):
        """Update daemon configuration."""
        if check_interval is not None:
            self.check_interval = max(60, check_interval)  # Minimum 1 minute
        if fetch_interval is not None:
            self.fetch_interval = max(300, fetch_interval)  # Minimum 5 minutes
