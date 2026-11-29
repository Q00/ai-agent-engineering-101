from datetime import datetime, timezone
def run(args, kit):
 return {'utc': datetime.fromtimestamp(args['timestamp'], timezone.utc).isoformat()}
