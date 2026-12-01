from pathlib import Path
import ast
def run(args,kit):
 p=Path('test_handler_choice_logic.py');s=p.read_text();old='if len(w)>=2 and w not in asked:asked.append(w)';new="if len(w)>=2 and w not in {'등급','상품명','용량','가격','기한','소비기한','수량','상태','조건','재고','아내','가족','상품','품목','확인','안내','시간','보관','포장','결제서','원가'} and w not in asked:asked.append(w)";assert old in s;s=s.replace(old,new,1);ast.parse(s);Path('test_s54_stopwords.txt' if kit.testing else str(p)).write_text(s);return {'ok':True}
