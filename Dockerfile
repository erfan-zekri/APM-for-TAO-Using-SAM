FROM python3.12

RUN pip install -r requirements-freeze.txt

CMD python src/main.py