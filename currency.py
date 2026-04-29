import requests

api_key = '22e0b19aed75be4128155120'

from_curr = input('Enter the source currency: ').upper()
to_curr = input('Enter destination curr: ').upper()
amt = float(input("Enter the amount: "))
base_url = f'https://v6.exchangerate-api.com/v6/{api_key}/latest/{from_curr}'

response = requests.get(base_url)
data = response.json()

if data['result'] == 'success' :
    conversion_rate = data['conversion_rates'][f'{to_curr}']
    convert = amt * conversion_rate
    print(f'{amt},{from_curr} is converted into {to_curr} that is: {convert} ')