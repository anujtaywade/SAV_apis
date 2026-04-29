from datetime import datetime, timezone, timedelta

import requests 

api_key = '2d10013abe684f8828710c8aa469e512'
city = input("Enter the city name: ")
base_url = f'https://api.openweathermap.org/data/2.5/weather?q={city}&appid={api_key}&units=metric'

response = requests.get(base_url)
data=response.json()

if data['cod'] == 200 :
    weather = data['weather'][0]
    main = data['main']
    wind = data['wind']
    city_timezone = timezone(timedelta(seconds=data['timezone']))
    timestamp = datetime.fromtimestamp(data['dt'], tz=city_timezone)

    print(f'Weather detils of the city {city}:')
    print(f"Timestamp: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Main weather: {weather['main']}")
    print(f'Wind speed {wind}:')
    print(f"Temperature: {main['temp']}°C")
    print(f"Humidity: {main['humidity']}%")
    print(f"Wind speed: {wind['speed']} m/s")
    print(f"")

