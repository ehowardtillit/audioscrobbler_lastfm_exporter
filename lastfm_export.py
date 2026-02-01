#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 ehowardtillit
"""
Last.fm to SQLite Exporter
Exports Last.fm scrobbles and statistics to a SQLite database

Features:
- Incremental exports (only fetches new scrobbles)
- Recovery mode to fetch missing historical data
- Progress persistence for resumable exports
- Robust retry logic with exponential backoff
- Top stats replacement (not append-only)
"""

import sqlite3
import requests
import time
import os
import sys
import json
from datetime import datetime
from typing import Optional, List, Dict
from pathlib import Path


class LastFmToSqlite:
    """Export Last.fm data to SQLite database"""
    
    def __init__(self, api_key: str, username: str, db_path: str = "lastfm_data.db"):
        """
        Initialize the Last.fm to SQLite exporter
        
        Args:
            api_key: Your Last.fm API key
            username: Last.fm username to export data for
            db_path: Path to SQLite database file
        """
        self.api_key = api_key
        self.username = username
        self.db_path = db_path
        self.base_url = "http://ws.audioscrobbler.com/2.0/"
        self.conn = None
        self.cursor = None
        self.db_existed = os.path.exists(db_path)
        self.progress_file = Path(db_path).parent / ".export_progress.json"
        
    def connect_db(self):
        """Connect to SQLite database and create tables if needed"""
        if not self.db_existed:
            print(f"Creating new database: {self.db_path}")
        else:
            print(f"Using existing database: {self.db_path}")
            
        self.conn = sqlite3.connect(self.db_path)
        self.cursor = self.conn.cursor()
        self._create_tables()
        
    def _create_tables(self):
        """Create database tables for Last.fm data (only if they don't exist)"""
        # Scrobbles table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS scrobbles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artist TEXT NOT NULL,
                artist_mbid TEXT,
                album TEXT,
                album_mbid TEXT,
                track TEXT NOT NULL,
                track_mbid TEXT,
                timestamp INTEGER NOT NULL,
                date_played TEXT NOT NULL,
                UNIQUE(artist, track, timestamp)
            )
        """)
        
        # Top artists table (with period for proper replacement)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS top_artists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artist TEXT NOT NULL,
                playcount INTEGER NOT NULL,
                mbid TEXT,
                url TEXT,
                period TEXT NOT NULL DEFAULT 'overall',
                fetch_date TEXT NOT NULL
            )
        """)
        
        # Top albums table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS top_albums (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artist TEXT NOT NULL,
                album TEXT NOT NULL,
                playcount INTEGER NOT NULL,
                mbid TEXT,
                url TEXT,
                period TEXT NOT NULL DEFAULT 'overall',
                fetch_date TEXT NOT NULL
            )
        """)
        
        # Top tracks table
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS top_tracks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                artist TEXT NOT NULL,
                track TEXT NOT NULL,
                playcount INTEGER NOT NULL,
                mbid TEXT,
                url TEXT,
                period TEXT NOT NULL DEFAULT 'overall',
                fetch_date TEXT NOT NULL
            )
        """)
        
        # Create indexes
        self.cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scrobbles_timestamp 
            ON scrobbles(timestamp)
        """)
        self.cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_scrobbles_artist 
            ON scrobbles(artist)
        """)
        self.cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_top_artists_period 
            ON top_artists(period)
        """)
        self.cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_top_albums_period 
            ON top_albums(period)
        """)
        self.cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_top_tracks_period 
            ON top_tracks(period)
        """)
        
        self.conn.commit()
        
    def _make_request(self, method: str, params: Dict, retries: int = 5) -> Optional[Dict]:
        """
        Make a request to Last.fm API with robust retry logic
        
        Args:
            method: API method to call
            params: Additional parameters for the request
            retries: Number of times to retry on failure
            
        Returns:
            JSON response or None if request fails
        """
        params.update({
            'method': method,
            'user': self.username,
            'api_key': self.api_key,
            'format': 'json'
        })
        
        for attempt in range(retries):
            try:
                response = requests.get(self.base_url, params=params, timeout=30)
                
                # Handle rate limiting
                if response.status_code == 429:
                    wait_time = int(response.headers.get('Retry-After', 60))
                    print(f"Rate limited. Waiting {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue
                
                # Handle server errors with exponential backoff
                if response.status_code >= 500:
                    wait_time = min(2 ** (attempt + 1), 60)  # Max 60 seconds
                    if attempt < retries - 1:
                        print(f"Server error {response.status_code} (attempt {attempt + 1}/{retries}). Retrying in {wait_time}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        print(f"Server error {response.status_code} after {retries} attempts")
                        return None
                
                response.raise_for_status()
                data = response.json()
                
                # Check for API-level errors
                if 'error' in data:
                    error_code = data.get('error')
                    error_msg = data.get('message', 'Unknown error')
                    # Some errors are retryable (like rate limits)
                    if error_code in [8, 11, 16, 29]:  # Temporary errors
                        wait_time = 2 ** (attempt + 1)
                        print(f"API error {error_code}: {error_msg}. Retrying in {wait_time}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        print(f"API error {error_code}: {error_msg}")
                        return None
                
                return data
                
            except requests.exceptions.Timeout:
                wait_time = 2 ** (attempt + 1)
                if attempt < retries - 1:
                    print(f"Timeout (attempt {attempt + 1}/{retries}). Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"Timeout after {retries} attempts")
                    return None
                    
            except requests.exceptions.RequestException as e:
                wait_time = 2 ** (attempt + 1)
                if attempt < retries - 1:
                    print(f"Request error (attempt {attempt + 1}/{retries}): {e}. Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"Request failed after {retries} attempts: {e}")
                    return None
        
        return None
    
    def _save_progress(self, progress_type: str, data: Dict):
        """Save progress to file for resumable exports"""
        progress = {}
        if self.progress_file.exists():
            try:
                progress = json.loads(self.progress_file.read_text())
            except:
                pass
        progress[progress_type] = data
        self.progress_file.write_text(json.dumps(progress, indent=2))
    
    def _load_progress(self, progress_type: str) -> Optional[Dict]:
        """Load saved progress"""
        if self.progress_file.exists():
            try:
                progress = json.loads(self.progress_file.read_text())
                return progress.get(progress_type)
            except:
                pass
        return None
    
    def _clear_progress(self, progress_type: str):
        """Clear saved progress after successful completion"""
        if self.progress_file.exists():
            try:
                progress = json.loads(self.progress_file.read_text())
                if progress_type in progress:
                    del progress[progress_type]
                    self.progress_file.write_text(json.dumps(progress, indent=2))
            except:
                pass
            
    def get_last_scrobble_timestamp(self) -> Optional[int]:
        """Get the timestamp of the most recent scrobble in the database"""
        self.cursor.execute("SELECT MAX(timestamp) FROM scrobbles")
        result = self.cursor.fetchone()[0]
        return result
    
    def get_first_scrobble_timestamp(self) -> Optional[int]:
        """Get the timestamp of the oldest scrobble in the database"""
        self.cursor.execute("SELECT MIN(timestamp) FROM scrobbles")
        result = self.cursor.fetchone()[0]
        return result
    
    def get_user_info(self) -> Optional[Dict]:
        """Get user information including registration date and total playcount"""
        data = self._make_request('user.getinfo', {})
        if data and 'user' in data:
            return data['user']
        return None
        
    def fetch_scrobbles(self, limit: int = 200, from_timestamp: Optional[int] = None, 
                        to_timestamp: Optional[int] = None, incremental: bool = True,
                        resume: bool = True):
        """
        Fetch and store scrobbles (listening history)
        
        Args:
            limit: Number of scrobbles per page (max 200)
            from_timestamp: Only fetch scrobbles after this timestamp
            to_timestamp: Only fetch scrobbles before this timestamp
            incremental: If True and DB exists, only fetch new scrobbles
            resume: If True, resume from saved progress
        """
        # Check for saved progress
        saved_progress = None
        if resume:
            saved_progress = self._load_progress('scrobbles')
            if saved_progress:
                print(f"Resuming from saved progress (page {saved_progress['last_page']})")
        
        # If incremental and DB existed, get last timestamp
        if incremental and self.db_existed and from_timestamp is None and not to_timestamp:
            from_timestamp = self.get_last_scrobble_timestamp()
            if from_timestamp:
                print(f"Fetching scrobbles since {datetime.fromtimestamp(from_timestamp).strftime('%Y-%m-%d %H:%M:%S')}")
        
        print("Fetching scrobbles...")
        
        start_page = 1
        if saved_progress and not from_timestamp and not to_timestamp:
            start_page = saved_progress.get('last_page', 1)
        
        page = start_page
        total_pages = None
        scrobbles_added = 0
        total_scrobbles_processed = 0
        consecutive_errors = 0
        max_consecutive_errors = 10
        
        while True:
            params = {
                'limit': limit,
                'page': page
            }
            
            if from_timestamp:
                params['from'] = from_timestamp
            if to_timestamp:
                params['to'] = to_timestamp
                
            data = self._make_request('user.getrecenttracks', params)
            
            if not data or 'recenttracks' not in data:
                consecutive_errors += 1
                print(f"Error fetching page {page} (consecutive errors: {consecutive_errors})")
                
                if consecutive_errors >= max_consecutive_errors:
                    print(f"Too many consecutive errors. Saving progress and stopping.")
                    self._save_progress('scrobbles', {
                        'last_page': page,
                        'from_timestamp': from_timestamp,
                        'to_timestamp': to_timestamp
                    })
                    break
                
                page += 1
                time.sleep(2)
                continue
            
            # Reset consecutive errors on success
            consecutive_errors = 0
            
            tracks = data['recenttracks']['track']
            
            # Get total pages from first request
            if total_pages is None:
                total_pages = int(data['recenttracks']['@attr']['totalPages'])
                total_items = int(data['recenttracks']['@attr']['total'])
                print(f"Total scrobbles to fetch: {total_items:,} ({total_pages:,} pages)")
            
            # Handle single track vs array of tracks
            if not isinstance(tracks, list):
                tracks = [tracks]
            
            # Handle empty response
            if not tracks:
                print(f"Page {page} returned empty, might be at the end")
                break
            
            print(f"Processing page {page}/{total_pages} ({len(tracks)} tracks)")
            
            for track in tracks:
                # Skip currently playing track
                if '@attr' in track and 'nowplaying' in track['@attr']:
                    continue
                
                # Skip if no date info (shouldn't happen but just in case)
                if 'date' not in track:
                    continue
                    
                try:
                    timestamp = int(track['date']['uts'])
                    date_played = track['date']['#text']
                    artist = track['artist']['#text'] if isinstance(track['artist'], dict) else track['artist']
                    artist_mbid = track['artist'].get('mbid', '') if isinstance(track['artist'], dict) else ''
                    album = track['album']['#text'] if isinstance(track['album'], dict) else track.get('album', '')
                    album_mbid = track['album'].get('mbid', '') if isinstance(track['album'], dict) else ''
                    track_name = track['name']
                    track_mbid = track.get('mbid', '')
                    
                    self.cursor.execute("""
                        INSERT OR IGNORE INTO scrobbles 
                        (artist, artist_mbid, album, album_mbid, track, track_mbid, timestamp, date_played)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (artist, artist_mbid, album, album_mbid, track_name, track_mbid, timestamp, date_played))
                    
                    if self.cursor.rowcount > 0:
                        scrobbles_added += 1
                    
                    total_scrobbles_processed += 1
                        
                except (KeyError, ValueError) as e:
                    print(f"Error processing track on page {page}: {e}")
                    continue
            
            # Commit after each page
            self.conn.commit()
            
            # Save progress every 50 pages
            if page % 50 == 0:
                self._save_progress('scrobbles', {
                    'last_page': page,
                    'from_timestamp': from_timestamp,
                    'to_timestamp': to_timestamp,
                    'scrobbles_added': scrobbles_added
                })
            
            # Show progress every 10 pages
            if page % 10 == 0:
                print(f"Progress: {scrobbles_added:,} new scrobbles added, {total_scrobbles_processed:,} processed")
            
            # Check if we've reached the last page
            if page >= total_pages:
                break
                
            page += 1
            time.sleep(0.25)  # Rate limiting
        
        # Clear progress on successful completion
        self._clear_progress('scrobbles')
        
        print(f"Completed: Added {scrobbles_added:,} new scrobbles (processed {total_scrobbles_processed:,} total)")
        return scrobbles_added
    
    def fetch_missing_history(self):
        """
        Fetch any missing historical scrobbles that weren't captured in earlier runs.
        Uses the 'to' parameter to fetch older data before the earliest scrobble in DB.
        """
        first_ts = self.get_first_scrobble_timestamp()
        if not first_ts:
            print("No scrobbles in database. Running full fetch instead.")
            return self.fetch_scrobbles(incremental=False)
        
        # Get user registration date
        user_info = self.get_user_info()
        if user_info:
            reg_ts = int(user_info['registered']['unixtime'])
            reg_date = datetime.fromtimestamp(reg_ts)
            first_date = datetime.fromtimestamp(first_ts)
            
            print(f"User registered: {reg_date.strftime('%Y-%m-%d')}")
            print(f"Earliest scrobble in DB: {first_date.strftime('%Y-%m-%d')}")
            
            if first_ts <= reg_ts + 86400:  # Within a day of registration
                print("No missing historical data detected.")
                return 0
            
            print(f"Fetching historical scrobbles before {first_date.strftime('%Y-%m-%d')}...")
        
        # Fetch scrobbles before our earliest record
        return self.fetch_scrobbles(to_timestamp=first_ts - 1, incremental=False)
        
    def fetch_top_artists(self, period: str = 'overall', limit: int = 100):
        """
        Fetch and store top artists, replacing existing data for the period
        
        Args:
            period: Time period (overall, 7day, 1month, 3month, 6month, 12month)
            limit: Number of artists to fetch
        """
        print(f"Fetching top artists ({period})...")
        
        data = self._make_request('user.gettopartists', {'period': period, 'limit': limit})
        
        if not data or 'topartists' not in data:
            print("Error fetching top artists")
            return
        
        # Delete existing data for this period
        self.cursor.execute("DELETE FROM top_artists WHERE period = ?", (period,))
        
        fetch_date = datetime.now().isoformat()
        
        for artist in data['topartists']['artist']:
            self.cursor.execute("""
                INSERT INTO top_artists (artist, playcount, mbid, url, period, fetch_date)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                artist['name'],
                int(artist['playcount']),
                artist.get('mbid', ''),
                artist.get('url', ''),
                period,
                fetch_date
            ))
            
        self.conn.commit()
        print(f"Updated {len(data['topartists']['artist'])} top artists ({period})")
        
    def fetch_top_albums(self, period: str = 'overall', limit: int = 100):
        """
        Fetch and store top albums, replacing existing data for the period
        
        Args:
            period: Time period (overall, 7day, 1month, 3month, 6month, 12month)
            limit: Number of albums to fetch
        """
        print(f"Fetching top albums ({period})...")
        
        data = self._make_request('user.gettopalbums', {'period': period, 'limit': limit})
        
        if not data or 'topalbums' not in data:
            print("Error fetching top albums")
            return
        
        # Delete existing data for this period
        self.cursor.execute("DELETE FROM top_albums WHERE period = ?", (period,))
        
        fetch_date = datetime.now().isoformat()
        
        for album in data['topalbums']['album']:
            self.cursor.execute("""
                INSERT INTO top_albums (artist, album, playcount, mbid, url, period, fetch_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                album['artist']['name'],
                album['name'],
                int(album['playcount']),
                album.get('mbid', ''),
                album.get('url', ''),
                period,
                fetch_date
            ))
            
        self.conn.commit()
        print(f"Updated {len(data['topalbums']['album'])} top albums ({period})")
        
    def fetch_top_tracks(self, period: str = 'overall', limit: int = 100):
        """
        Fetch and store top tracks, replacing existing data for the period
        
        Args:
            period: Time period (overall, 7day, 1month, 3month, 6month, 12month)
            limit: Number of tracks to fetch
        """
        print(f"Fetching top tracks ({period})...")
        
        data = self._make_request('user.gettoptracks', {'period': period, 'limit': limit})
        
        if not data or 'toptracks' not in data:
            print("Error fetching top tracks")
            return
        
        # Delete existing data for this period
        self.cursor.execute("DELETE FROM top_tracks WHERE period = ?", (period,))
        
        fetch_date = datetime.now().isoformat()
        
        for track in data['toptracks']['track']:
            self.cursor.execute("""
                INSERT INTO top_tracks (artist, track, playcount, mbid, url, period, fetch_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                track['artist']['name'],
                track['name'],
                int(track['playcount']),
                track.get('mbid', ''),
                track.get('url', ''),
                period,
                fetch_date
            ))
            
        self.conn.commit()
        print(f"Updated {len(data['toptracks']['track'])} top tracks ({period})")
        
    def get_stats(self):
        """Print database statistics"""
        self.cursor.execute("SELECT COUNT(*) FROM scrobbles")
        scrobbles_count = self.cursor.fetchone()[0]
        
        self.cursor.execute("SELECT COUNT(DISTINCT artist) FROM scrobbles")
        artists_count = self.cursor.fetchone()[0]
        
        self.cursor.execute("SELECT MIN(timestamp), MAX(timestamp) FROM scrobbles")
        min_ts, max_ts = self.cursor.fetchone()
        
        print("\n=== Database Statistics ===")
        print(f"Total scrobbles: {scrobbles_count:,}")
        print(f"Unique artists: {artists_count:,}")
        
        if min_ts and max_ts:
            min_date = datetime.fromtimestamp(min_ts).strftime('%Y-%m-%d')
            max_date = datetime.fromtimestamp(max_ts).strftime('%Y-%m-%d')
            print(f"Date range: {min_date} to {max_date}")
        
        # Compare with Last.fm
        user_info = self.get_user_info()
        if user_info:
            api_playcount = int(user_info.get('playcount', 0))
            if api_playcount > 0:
                missing = api_playcount - scrobbles_count
                pct = (scrobbles_count / api_playcount) * 100
                if pct < 99.0:  # Only warn if less than 99% synced
                    print(f"\n⚠ Last.fm reports {api_playcount:,} scrobbles ({missing:,} difference)")
                    print("  Run with --recover to fetch missing historical data")
                else:
                    print(f"\n✓ Synced {scrobbles_count:,} of {api_playcount:,} scrobbles ({pct:.1f}%)")
            
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            print(f"\nData exported to {self.db_path}")


def load_env_file(env_path: str = ".env"):
    """Load environment variables from .env file"""
    env_file = Path(env_path)
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip())


def main():
    """Main execution function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Export Last.fm scrobbles to SQLite')
    parser.add_argument('--recover', action='store_true', 
                        help='Recover missing historical scrobbles')
    parser.add_argument('--full', action='store_true',
                        help='Full export (not incremental)')
    parser.add_argument('--no-stats', action='store_true',
                        help='Skip fetching top artists/albums/tracks')
    args = parser.parse_args()
    
    # Load .env file if it exists
    script_dir = Path(__file__).parent
    load_env_file(script_dir / ".env")
    
    # Read configuration from environment variables
    API_KEY = os.environ.get('LASTFM_API_KEY', '')
    USERNAME = os.environ.get('LASTFM_USERNAME', '')
    DB_PATH = os.environ.get('LASTFM_DB_PATH', str(script_dir / 'lastfm_data.db'))
    
    # Validate configuration
    if not API_KEY or API_KEY == 'your_api_key_here':
        print("ERROR: LASTFM_API_KEY not set")
        print("Please set LASTFM_API_KEY environment variable or create a .env file")
        print("See .env.example for reference")
        sys.exit(1)
    
    if not USERNAME or USERNAME == 'your_username_here':
        print("ERROR: LASTFM_USERNAME not set")
        print("Please set LASTFM_USERNAME environment variable or create a .env file")
        sys.exit(1)
    
    print(f"Starting Last.fm export for user: {USERNAME}")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Create exporter instance
    exporter = LastFmToSqlite(API_KEY, USERNAME, DB_PATH)
    
    try:
        # Connect to database
        exporter.connect_db()
        
        if args.recover:
            # Recover missing historical data
            exporter.fetch_missing_history()
        else:
            # Normal incremental or full export
            exporter.fetch_scrobbles(incremental=not args.full)
        
        # Fetch top stats (replacing old data)
        if not args.no_stats:
            exporter.fetch_top_artists()
            exporter.fetch_top_albums()
            exporter.fetch_top_tracks()
        
        # Show statistics
        exporter.get_stats()
        
        print("\n=== Export completed successfully ===")
        return 0
        
    except KeyboardInterrupt:
        print("\n\nExport interrupted by user. Progress has been saved.")
        print("Run again to resume from where you left off.")
        return 1
        
    except Exception as e:
        print(f"\nERROR: Export failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
        
    finally:
        exporter.close()


if __name__ == "__main__":
    sys.exit(main())
