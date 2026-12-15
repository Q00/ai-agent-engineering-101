#!/bin/bash
# Start the r4v1 shop if its tmux session is missing.
tmux has-session -t r4v1 2>/dev/null && exit 0
cd ~/r4-v1 && tmux new -d -s r4v1 ~/r4-v1/run.sh
echo "$(date "+%F %T") started r4v1" >> ~/r4-v1/ensure.log
