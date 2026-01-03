from apscheduler.schedulers.blocking import BlockingScheduler
import subprocess
import os

# Path to your main script
MAIN_SCRIPT = 'main.py'

# How often to run (in hours)
INTERVAL_HOURS = 4

def run_unsubscriber():
    print('Running Gmail Unsubscriber...')
    # Use subprocess to run the main script
    result = subprocess.run(['python', MAIN_SCRIPT], capture_output=True, text=True)
    print(result.stdout)
    if result.stderr:
        print('Error:', result.stderr)

if __name__ == '__main__':
    scheduler = BlockingScheduler()
    scheduler.add_job(run_unsubscriber, 'interval', hours=INTERVAL_HOURS, next_run_time=None)
    print(f'Starting scheduler: will run every {INTERVAL_HOURS} hours.')
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        print('Scheduler stopped.')
