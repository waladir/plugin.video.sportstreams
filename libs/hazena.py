# -*- coding: utf-8 -*-
import re
import sys
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon

from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urljoin
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

import json
import time
from datetime import datetime, timezone

from libs.utils import get_url

if len(sys.argv) > 1:
    _handle = int(sys.argv[1])

ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:156.0) Gecko/20100101 Firefox/156.0'

def call_api(url, data = None, method = None, token = None):
    import ssl 
    try:
        _create_unverified_https_context = ssl._create_unverified_context
    except AttributeError:
        pass
    else:
        ssl._create_default_https_context = _create_unverified_https_context    
    addon = xbmcaddon.Addon()
    headers = {'User-Agent': ua, 'Accept': 'application/json; charset=utf-8', 'site-id': 'CZE_HD'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if data != None:
        headers['Content-Type'] = 'application/json; charset=utf-8'
        data = json.dumps(data).encode('utf-8')
    if method is not None:
        request = Request(url = url , data = data, method = method, headers = headers)
    else:
        request = Request(url = url , data = data, headers = headers)

    if addon.getSetting('log_api_calls') == 'true':
        xbmc.log(str(url))
        xbmc.log(str(data))
    try:
        html = urlopen(request).read()
        if addon.getSetting('log_api_calls') == 'true':
            xbmc.log(str(html))
        if html and len(html) > 0:
            data = json.loads(html)
            return data
        else:
            return []
    except HTTPError as e:
        return { 'err' : e.reason }  
    except URLError as e:
        return { 'err' : e.reason }      
        
def get_hazena_live_streams():
    live_streams = []
    # response = call_api(url = 'https://api.nike.sk/api/nikeone/v1/stream/lobby')
    # if len(response) > 0:
    #     for event in response:
    #         if 'match' in event and event['betOffer'] in ['LIVE', 'PREMATCH']:
    #             if 'stream' in event and 'streamParamId' in event['stream'] and event['stream']['streamParamId'] != 'NTV_DEFAULT':
    #                 url = event['stream']['streamParamId']
    #             else:
    #                 url = None
    #             title = event['match']['home']['sk'] + ' - ' + event['match']['away']['sk']
    #             description = event['tournamentName']['sk']
    #             startts = int(time.mktime(time.strptime(event['match']["startTime"][:-6], '%Y-%m-%dT%H:%M:%S')))
    #             image = 'https://api.nike.sk/api/cake-cms/nike-tv-image/?matchId=' + str(event['match']['id']) + '&tournamentId=' + str(event['match']['tournamentId']) + '&awayId=' + str(event['participants'][1]) + '&homeId=' + str(event['participants'][0]) + '&subTypeId=&mimeType=webp'
    #             if event['match']['isLive'] == True and event['stream']['streamParamId'] != 'NTV_DEFAULT':
    #                 live_streams.append({ 'service' : 'nike.sk', 'type' : 'live', 'link' : url, 'playable' : 1, 'cas' : time.strftime('%H:%M', time.strptime(event['match']["startTime"][:-6], '%Y-%m-%dT%H:%M:%S')),  'startts' : startts, 'endts' : None, 'title' : title, 'image' : image})
    #             else:
    #                 live_streams.append({ 'service' : 'nike.sk', 'type' : 'future', 'link' : url, 'playable' : 0, 'cas' : time.strftime('%d.%m.%Y %H:%M', time.strptime(event['match']["startTime"][:-6], '%Y-%m-%dT%H:%M:%S')), 'startts' : startts, 'endts' : None, 'title' : title, 'image' : image})
    return live_streams

def list_hazena_live(label):
    xbmcplugin.setPluginCategory(_handle, label)
    streams = get_hazena_live_streams()
    for stream in streams:
        if stream['type'] == 'live':
            list_item = xbmcgui.ListItem(label = stream['title'] +  ' (' + stream["cas"] + ')')
            list_item.setInfo('video', {'title' : stream['title']}) 
            list_item.setArt({'icon': stream['image']})
            url = get_url(action='play_hazena_stream', id = stream['link'], type = 'live') 
            list_item.setContentLookup(False)          
            list_item.setProperty('IsPlayable', 'true')        
            xbmcplugin.addDirectoryItem(_handle, url, list_item, False)
        if stream['type'] == 'future':
            list_item = xbmcgui.ListItem(label = '[COLOR = gray]' + stream['title'] +  ' (' + stream["cas"] + ')' + '[/COLOR]')
            list_item.setInfo('video', {'title' : stream['title']}) 
            list_item.setArt({'icon': stream['image']})
            url = get_url(action='play_hazena_stream', id = stream['link'], type = 'future') 
            list_item.setProperty('IsPlayable', 'false')        
            xbmcplugin.addDirectoryItem(_handle, url, list_item, False)
    xbmcplugin.endOfDirectory(_handle)    

def get_hazena_fixed_manifest(url):
    # Část záznamů má v manifestu EXT-X-PROGRAM-DATE-TIME až za EXTINF. inputstream.adaptive pak špatně spočítá
    # délku streamu a Kodi nenabídne přetáčení. Pro tyto záznamy vrací manifest bez těchto tagů, jinak None.
    try:
        request = Request(url = url, headers = {'User-Agent': ua})
        with urlopen(request, timeout = 10) as response:
            base_url = response.geturl()
            manifest = response.read().decode('utf-8')
    except (OSError, ValueError) as e:
        xbmc.log('Hazena.tv: nepodařilo se načíst manifest: ' + str(e), xbmc.LOGWARNING)
        return None
    # živé vysílání (bez EXT-X-ENDLIST) se musí průběžně aktualizovat, proto se nechává beze změny
    if '#EXT-X-ENDLIST' not in manifest or not re.search(r'#EXTINF:[^\n]*\n#EXT-X-PROGRAM-DATE-TIME:', manifest):
        return None
    lines = []
    for line in manifest.splitlines():
        if line.startswith('#EXT-X-PROGRAM-DATE-TIME:'):
            continue
        if line.startswith('#'):
            line = re.sub(r'URI="([^"]+)"', lambda match: 'URI="' + urljoin(base_url, match.group(1)) + '"', line)
        elif line.strip():
            line = urljoin(base_url, line.strip())
        lines.append(line)
    return ('\n'.join(lines) + '\n').encode('utf-8')

def create_hazena_manifest_server(manifest):
    # inputstream.adaptive umí načíst manifest jen přes HTTP, ne z lokálního souboru
    class ManifestHandler(BaseHTTPRequestHandler):
        timeout = 5
        def do_HEAD(self):
            self.send_response(200)
            self.send_header('Content-Type', 'application/vnd.apple.mpegurl')
            self.send_header('Content-Length', str(len(manifest)))
            self.end_headers()

        def do_GET(self):
            self.do_HEAD()
            self.wfile.write(manifest)
            self.server.last_request = time.time()

        def log_message(self, format, *args):
            pass
    server = HTTPServer(('127.0.0.1', 0), ManifestHandler)
    server.timeout = 0.5
    server.last_request = None
    return server

def serve_hazena_manifest(server):
    # manifest se načítá jen při startu přehrávání, server se ukončí 10 s po posledním požadavku (nejpozději po 60 s)
    monitor = xbmc.Monitor()
    start = time.time()
    try:
        while not monitor.abortRequested() and time.time() - start < 60:
            if server.last_request is not None and time.time() - server.last_request > 10:
                break
            server.handle_request()
    finally:
        server.server_close()

def play_hazena_stream(id):
    addon = xbmcaddon.Addon()
    if addon.getSetting('hazena_username') == '' or addon.getSetting('hazena_password') == '':
        xbmcgui.Dialog().notification('Hazena.tv', 'Pro přehrávání streamů z Hazena.tv je potřeba zadat přihlašovací údaje v nastavení doplňku.', xbmcgui.NOTIFICATION_ERROR, 5000)
        return    
    response = call_api(url = 'https://www.hazena.tv/api/user/login', data = {'userName': addon.getSetting('hazena_username'), 'password': addon.getSetting('hazena_password')}, method = 'POST')
    if not response.get('accessToken'):
        xbmcgui.Dialog().notification('Hazena.tv', 'Nepodařilo se přihlásit do Hazena.tv.', xbmcgui.NOTIFICATION_ERROR, 3000)
        return
    token = response['accessToken']
    response = call_api(url = 'https://api.livearenasports.com/broadcast/' + str(id) + '/video', token = token)
    url = response['videos'][0]['url']
    server = None
    manifest = get_hazena_fixed_manifest(url)
    if manifest is not None:
        server = create_hazena_manifest_server(manifest)
        url = 'http://127.0.0.1:' + str(server.server_port) + '/hazena.m3u8'
    list_item = xbmcgui.ListItem()
    list_item.setMimeType('application/vnd.apple.mpegurl')
    list_item.setContentLookup(False)
    list_item.setProperty('inputstream','inputstream.adaptive')
    list_item.setProperty('inputstream.adaptive.manifest_type','hls')
    list_item.setPath(url)
    xbmcplugin.setResolvedUrl(_handle, True, list_item)
    if server is not None:
        serve_hazena_manifest(server)

def list_hazena_competition(label, id):
    xbmcplugin.setPluginCategory(_handle, label)
    response = call_api(url = 'https://www.hazena.tv/api/site/structure?slug=' + id)
    if len(response) > 0 and 'competitions' in response[0] and len(response[0]['competitions']) > 0:
        id = response[0]['competitions'][0]['id']
    start_to = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
    response = call_api(url = 'https://www.hazena.tv/api/broadcast/?page-index=0&page-size=96&competition-id=' + id + '&start-to=' + start_to + '&include-live=false&sort-column=start&sort-order=Descending')
    for item in response:
        if 'homeTeam' in item and 'awayTeam' in item:
            if 'teamName' in item['homeTeam'] and 'teamName' in item['awayTeam']:   
                title = item['homeTeam']['teamName'] + ' - ' + item['awayTeam']['teamName']
            else:
                title = item['homeTeam'].get('name', '') + ' - ' + item['awayTeam'].get('name', '')
        else:
            title = item.get('name', '')
        list_item = xbmcgui.ListItem(label = title  + '\n[COLOR=gray]' + time.strftime('%d.%m.%Y %H:%M', time.strptime(item["start"][:-10], '%Y-%m-%dT%H:%M:%S')) + '[/COLOR]')
        list_item.setInfo('video', {'title' : title, 'plot' : title + '\n' + time.strftime('%d.%m.%Y %H:%M', time.strptime(item["start"][:-10], '%Y-%m-%dT%H:%M:%S'))}) 
        url = get_url(action='play_hazena_stream', id = item['id']) 
        list_item.setContentLookup(False)          
        list_item.setProperty('IsPlayable', 'true')        
        xbmcplugin.addDirectoryItem(_handle, url, list_item, False)
    xbmcplugin.endOfDirectory(_handle, cacheToDisc = True)

def list_hazena_category(label, id):
    xbmcplugin.setPluginCategory(_handle, label)
    structure = {}
    response = call_api(url = 'https://www.hazena.tv/api/site/structure?include-hidden=false')
    for item in response:
        if item['type'] == 'EVENT':
            structure[item['slug']] = {'competitions': item['competitions'], 'id': item['id']}
    response = call_api(url = 'https://www.hazena.tv/api/site/content/featured-content-template?site-item-id=' + id)
    if 'contentItems' in response and len(response['contentItems']) > 0:
        for item in response['contentItems']:
            if item.get('target', {}).get('type', '') in ['SITE_ITEM', 'COMPETITION']:
                list_item = xbmcgui.ListItem(label = item.get('title', ''))
                image = item.get('background', {}).get('image', {}).get('fullLink', '')
                if image:
                    list_item.setArt({'icon': image})
                if item['target']['targetId'] in structure and len(structure.get(item['target']['targetId'], {}).get('competitions', [])) == 0:
                    url = get_url(action='list_hazena_category', label = item['title'], id = structure.get(item['target']['targetId'], {}).get('id'))  
                else:
                    url = get_url(action='list_hazena_competition', label = label + ' / ' + item['title'], id = item['target']['targetId'])  
                xbmcplugin.addDirectoryItem(_handle, url, list_item, True)
        xbmcplugin.endOfDirectory(_handle, cacheToDisc = True)
    else:
        competitionIds = []
        for item in structure:
            if structure[item]['id'] == id:
                for competition in structure[item]['competitions']:
                    competitionIds.append('competition-id=' + competition['id'])

        start_to = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'
        response = call_api(url = 'https://www.hazena.tv/api/broadcast/?page-index=0&page-size=96&' + '&'.join(competitionIds) + '&start-to=' + start_to + '&include-live=false&sort-column=start&sort-order=Descending')
        for item in response:
            if 'homeTeam' in item and 'awayTeam' in item:
                if 'teamName' in item['homeTeam'] and 'teamName' in item['awayTeam']:   
                    title = item['homeTeam']['teamName'] + ' - ' + item['awayTeam']['teamName']
                else:
                    title = item['homeTeam'].get('name', '') + ' - ' + item['awayTeam'].get('name', '')
            else:
                title = item.get('name', '')
            list_item = xbmcgui.ListItem(label = title  + '\n[COLOR=gray]' + time.strftime('%d.%m.%Y %H:%M', time.strptime(item["start"][:-10], '%Y-%m-%dT%H:%M:%S')) + '[/COLOR]')
            list_item.setInfo('video', {'title' : title, 'plot' : title + '\n' + time.strftime('%d.%m.%Y %H:%M', time.strptime(item["start"][:-10], '%Y-%m-%dT%H:%M:%S'))}) 
            url = get_url(action='play_hazena_stream', id = item['id']) 
            list_item.setContentLookup(False)          
            list_item.setProperty('IsPlayable', 'true')        
            xbmcplugin.addDirectoryItem(_handle, url, list_item, False)
        xbmcplugin.endOfDirectory(_handle, cacheToDisc = True)

def list_hazena_main(label):
    xbmcplugin.setPluginCategory(_handle, label)

    list_item = xbmcgui.ListItem(label = 'Live a plánované streamy')
    url = get_url(action='list_hazena_live', label = 'Live a plánované streamy')  
    xbmcplugin.addDirectoryItem(_handle, url, list_item, True)

    response = call_api(url = 'https://www.hazena.tv/api/site/structure?include-hidden=false')
    root = None
    for item in response:
        if item['type'] == 'ROOT':
            root = item['id']
    if root is not None:
        for item in reversed(response):
            if item.get('parentId', '') == root:
                print(item)
                print(item['competitions'])
                list_item = xbmcgui.ListItem(label = item['name'])
                url = get_url(action='list_hazena_category', label = item['name'], id = item['id'])  
                xbmcplugin.addDirectoryItem(_handle, url, list_item, True)
    xbmcplugin.endOfDirectory(_handle, cacheToDisc = True)
