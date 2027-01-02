from streamlit.testing.v1 import AppTest
a=AppTest.from_file('app.py',default_timeout=20).run()
for page in a.radio[0].options:
    a.radio[0].set_value(page).run()
    assert not a.exception,a.exception
    print(page)
