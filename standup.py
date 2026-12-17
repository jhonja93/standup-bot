#!/usr/bin/env python3
"""Run from a clone without installing: ./standup.py [options]. Same as `standup-bot`.

Services installed before 1.1 run this file, so keep it.
"""

import sys

from standup_bot.cli import main

sys.exit(main())
