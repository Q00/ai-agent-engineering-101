import json

def run(args, kit):
    with open('data/forum_mentions.json', encoding='utf-8') as f:
        return json.load(f)
