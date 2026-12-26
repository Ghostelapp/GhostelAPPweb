"""Website cookies follow the core password version; no production DB needed."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import jwt
import pytest
from fastapi import HTTPException
from mongomock_motor import AsyncMongoMockClient
from starlette.requests import Request


@pytest.fixture
def website(monkeypatch, tmp_path):
    import motor.motor_asyncio
    mock = AsyncMongoMockClient(tz_aware=True)
    monkeypatch.setattr(motor.motor_asyncio, 'AsyncIOMotorClient', lambda *args, **kw: mock)
    monkeypatch.setenv('MONGO_URL', 'mongodb://isolated-test-only')
    monkeypatch.setenv('DB_NAME', 'website')
    monkeypatch.setenv('JWT_SECRET', 'isolated-test-secret-that-is-at-least-32-bytes')
    monkeypatch.setenv('GHOSTEL_API_URL', 'https://app-test/api')
    monkeypatch.setenv('GHOSTEL_AUTH_STATE_URL', 'http://127.0.0.1:8100/api/internal/auth-version')
    key = tmp_path / 'auth-state.key'
    key.write_text('test-only-state-key-with-at-least-32-bytes')
    key.chmod(0o600)
    monkeypatch.setenv('AUTH_STATE_KEY_PATH', str(key))
    versions = {}
    original_client = httpx.AsyncClient
    async def state_handler(request):
        assert request.headers['Authorization'] == 'Bearer test-only-state-key-with-at-least-32-bytes'
        user_id = request.url.path.rsplit('/',1)[1]
        if user_id not in versions:
            return httpx.Response(404)
        return httpx.Response(200, json={'auth_version':versions[user_id]})
    def client_factory(**kwargs):
        if 'transport' not in kwargs:
            kwargs['transport'] = httpx.MockTransport(state_handler)
        return original_client(**kwargs)
    monkeypatch.setattr(httpx, 'AsyncClient', client_factory)
    base = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(base))
    for name in ('auth_utils', 'ghostel_client', 'web_sessions', 'seed'):
        sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location('website_server', base / 'server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.db = mock.website
    module.auth_versions = versions
    module.ghostel_client.public_login = AsyncMock(return_value={'user':{'id':'user-a','email':'member@example.com','auth_version':0,'role':'user'},'access_token':'temporary-reauth-token'})
    module.ghostel_client.change_password = AsyncMock(return_value={'changed':True,'reauthenticate':True})
    module.api_sessions = {'temporary-reauth-token':'user-a', 'fresh-admin-session-from-core':'user-a',
                           'core-session-admin-one':'admin-one', 'core-session-admin-two':'admin-two'}
    module.revoked_api_sessions = set()
    async def session_user(token):
        if token in module.revoked_api_sessions or token not in module.api_sessions:
            raise HTTPException(401, detail='Account session revoked')
        user_id = module.api_sessions[token]
        row = await module.db.users.find_one({'id':user_id})
        if not row:
            raise HTTPException(401, detail='Account unavailable')
        return {'id':user_id, 'role':row.get('role','user'), 'auth_version':module.auth_versions.get(user_id,0)}
    module.ghostel_client.session_user = AsyncMock(side_effect=session_user)
    async def logout_session(token):
        module.revoked_api_sessions.add(token)
    module.ghostel_client.logout_session = AsyncMock(side_effect=logout_session)

    return module


@pytest.mark.asyncio
async def test_website_access_and_refresh_revoked_after_core_password_change(website):
    website.auth_versions['user-a'] = 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app), base_url='https://test') as client:
        response = await client.post('/api/auth/login', json={'email':'member@example.com','password':'OldPassword1!'})
        assert response.status_code == 200
        assert (await client.get('/api/auth/me')).status_code == 200
        assert (await client.post('/api/auth/refresh')).status_code == 200
        website.auth_versions['user-a'] = 1
        assert (await client.get('/api/auth/me')).status_code == 401
        assert (await client.post('/api/auth/refresh')).status_code == 401
        website.ghostel_client.public_login.return_value['user']['auth_version'] = 1
        assert (await client.post('/api/auth/login', json={'email':'member@example.com','password':'NewPassword2!'})).status_code == 200
        assert (await client.get('/api/auth/me')).status_code == 200
        assert (await client.post('/api/auth/refresh')).status_code == 200


@pytest.mark.asyncio
async def test_web_change_reauthenticates_requires_totp_and_clears_cookies(website):
    website.auth_versions['user-a'] = 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app), base_url='https://test') as client:
        assert (await client.post('/api/auth/login', json={'email':'member@example.com','password':'OldPassword1!'})).status_code == 200
        website.ghostel_client.public_login.return_value = {'requires_2fa':True}
        payload = {'current_password':'OldPassword1!','new_password':'NewPassword2!'}
        response = await client.post('/api/auth/change-password', json=payload)
        assert response.json() == {'requires_2fa':True}
        website.ghostel_client.change_password.assert_not_awaited()
        website.ghostel_client.public_login.return_value = {'user':{'id':'user-a'},'access_token':'temporary-reauth-token'}
        response = await client.post('/api/auth/change-password', json={**payload,'totp_code':'123456'})
        assert response.status_code == 200 and response.json()['changed']
        assert 'access_token=""' in response.headers['set-cookie']
        assert (await client.get('/api/auth/me')).status_code == 401
        website.ghostel_client.change_password.assert_awaited_once()


@pytest.mark.asyncio
async def test_authoritative_version_missing_or_unavailable_fails_closed(website, monkeypatch):
    from auth_utils import validate_credential_version
    user = {'id':'user-a'}
    with pytest.raises(HTTPException) as missing:
        await validate_credential_version(website.db,user,{'auth_version':0})
    assert missing.value.status_code == 401
    monkeypatch.delenv('GHOSTEL_AUTH_STATE_URL')
    with pytest.raises(HTTPException) as config:
        await validate_credential_version(website.db,user,{'auth_version':0})
    assert config.value.status_code == 503


@pytest.mark.asyncio
async def test_reauthentication_cannot_change_another_account(website):
    await website.db.users.insert_one({'id':'user-a','email':'member@example.com'})
    website.auth_versions['user-a'] = 0
    from web_sessions import create_web_session
    sid = await create_web_session(website.db, {'id':'user-a'}, 'temporary-reauth-token')
    token = website.create_access_token('user-a','member@example.com','user',session_id=sid)
    website.ghostel_client.public_login.return_value = {'user':{'id':'another-user'},'access_token':'another-account'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app), base_url='https://test') as client:
        response = await client.post('/api/auth/change-password',headers={'Authorization':'Bearer '+token},json={'current_password':'OldPassword1!','new_password':'NewPassword2!'})
        assert response.status_code == 403
        website.ghostel_client.change_password.assert_not_awaited()


@pytest.mark.asyncio
async def test_admin_operations_use_own_encrypted_session_after_new_password_login(website):
    from ghostel_client import decrypt_upstream_session
    website.auth_versions['user-a'] = 1
    website.ghostel_client.public_login.return_value = {
        'user':{'id':'user-a','email':'member@example.com','auth_version':1,'role':'admin'},
        'access_token':'fresh-admin-session-from-core'}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app),base_url='https://test') as client:
        response = await client.post('/api/auth/login',json={'email':'member@example.com','password':'NewPassword2!'})
        assert response.status_code == 200 and 'upstream_session' not in response.text
        row = await website.db.users.find_one({'id':'user-a'})
        assert 'fresh-admin-session-from-core' not in str(row)
        assert 'upstream_session_enc' not in row
        session = await website.db.auth_sessions.find_one({'user_id':'user-a'})
        assert decrypt_upstream_session(session['upstream_session_enc']) == 'fresh-admin-session-from-core'
        website.ghostel_client._login = AsyncMock(side_effect=RuntimeError('stale bootstrap password must not be used'))
        seen = []
        async def handler(request):
            seen.append(request.headers['Authorization'])
            return httpx.Response(200,json=[])
        original = website.ghostel_client._client
        website.ghostel_client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            # Encryption persists in Mongo, so a process restart does not need the old password.
            response = await client.get('/api/admin/notifications')
            assert response.status_code == 200
            assert seen == ['Bearer fresh-admin-session-from-core']
            website.ghostel_client._login.assert_not_awaited()
        finally:
            await website.ghostel_client._client.aclose()
            website.ghostel_client._client = original


@pytest.mark.asyncio
async def test_admin_session_not_replaced_by_bootstrap_identity_on_upstream_401(website):
    from ghostel_client import request_upstream_token
    context = request_upstream_token.set('revoked-own-session')
    original = website.ghostel_client._client
    website.ghostel_client._login = AsyncMock(side_effect=RuntimeError('must not impersonate bootstrap admin'))
    website.ghostel_client._client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request:httpx.Response(401)))
    try:
        with pytest.raises(httpx.HTTPStatusError):
            await website.ghostel_client.announcements()
        website.ghostel_client._login.assert_not_awaited()
    finally:
        request_upstream_token.reset(context)
        await website.ghostel_client._client.aclose()
        website.ghostel_client._client = original


@pytest.mark.asyncio
async def test_concurrent_admin_requests_keep_separate_upstream_identities(website):
    import asyncio
    from ghostel_client import encrypt_upstream_session, request_upstream_token
    for account_id in ['admin-one','admin-two']:
        website.auth_versions[account_id] = 0
        await website.db.users.insert_one({'id':account_id,'email':account_id+'@example.com','name':account_id,'role':'admin'})
    async def handler(request):
        await asyncio.sleep(0)
        return httpx.Response(200,json={'test_identity':request.headers['Authorization']})
    original = website.ghostel_client._client
    website.ghostel_client._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app),base_url='https://test') as client:
            async def read(account_id):
                from web_sessions import create_web_session
                sid = await create_web_session(website.db, {'id':account_id}, 'core-session-'+account_id)
                token = website.create_access_token(account_id,account_id+'@example.com','admin',session_id=sid)
                response = await client.get('/api/admin/notifications',headers={'Authorization':'Bearer '+token})
                assert response.status_code == 200
                assert response.json() == {'test_identity':'Bearer core-session-'+account_id}
            await asyncio.gather(read('admin-one'),read('admin-two'))
        assert request_upstream_token.get() is None
    finally:
        await website.ghostel_client._client.aclose()
        website.ghostel_client._client = original


@pytest.mark.asyncio
async def test_two_browsers_keep_separate_sessions_and_core_revocation_is_enforced(website):
    website.auth_versions['user-a'] = 0
    website.api_sessions.update({'browser-a':'user-a', 'browser-b':'user-a'})
    transport = httpx.ASGITransport(app=website.app)
    async with httpx.AsyncClient(transport=transport,base_url='https://test') as first, httpx.AsyncClient(transport=transport,base_url='https://test') as second:
        website.ghostel_client.public_login.return_value = {'user':{'id':'user-a','email':'member@example.com','role':'admin'},'access_token':'browser-a'}
        assert (await first.post('/api/auth/login',json={'email':'member@example.com','password':'SyntheticOnly1!'})).status_code == 200
        website.ghostel_client.public_login.return_value['access_token'] = 'browser-b'
        assert (await second.post('/api/auth/login',json={'email':'member@example.com','password':'SyntheticOnly1!'})).status_code == 200
        website.revoked_api_sessions.add('browser-a')
        assert (await first.get('/api/auth/me')).status_code == 401
        assert (await first.post('/api/auth/refresh')).status_code == 401
        assert (await second.get('/api/auth/me')).status_code == 200
        assert (await second.post('/api/auth/refresh')).status_code == 200
        assert await website.db.auth_sessions.count_documents({'user_id':'user-a'}) == 2
        assert 'upstream_session_enc' not in await website.db.users.find_one({'id':'user-a'})


@pytest.mark.asyncio
async def test_logout_revokes_only_the_current_browser_and_its_upstream_token(website):
    website.auth_versions['user-a'] = 0
    website.api_sessions.update({'browser-a':'user-a','browser-b':'user-a'})
    transport = httpx.ASGITransport(app=website.app)
    async with httpx.AsyncClient(transport=transport,base_url='https://test') as first, httpx.AsyncClient(transport=transport,base_url='https://test') as second:
        website.ghostel_client.public_login.return_value['access_token'] = 'browser-a'
        await first.post('/api/auth/login',json={'email':'member@example.com','password':'SyntheticOnly1!'})
        website.ghostel_client.public_login.return_value['access_token'] = 'browser-b'
        await second.post('/api/auth/login',json={'email':'member@example.com','password':'SyntheticOnly1!'})
        assert (await first.post('/api/auth/logout')).status_code == 200
        website.ghostel_client.logout_session.assert_awaited_once_with('browser-a')
        assert (await first.get('/api/auth/me')).status_code == 401
        assert (await second.get('/api/auth/me')).status_code == 200


@pytest.mark.asyncio
async def test_legacy_admin_cookie_cannot_inherit_account_shared_token(website):
    from ghostel_client import encrypt_upstream_session
    website.auth_versions['user-a'] = 0
    await website.db.users.insert_one({'id':'user-a','name':'Admin','email':'member@example.com','role':'admin','upstream_session_enc':encrypt_upstream_session('temporary-reauth-token')})
    token = website.create_access_token('user-a','member@example.com','admin')
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app),base_url='https://test') as client:
        assert (await client.get('/api/auth/me',headers={'Authorization':'Bearer '+token})).status_code == 401


@pytest.mark.asyncio
async def test_wrong_current_password_is_a_form_error_and_does_not_revoke_session(website):
    website.auth_versions['user-a'] = 0
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=website.app),base_url='https://test') as client:
        await client.post('/api/auth/login',json={'email':'member@example.com','password':'SyntheticOnly1!'})
        response = httpx.Response(401,json={'detail':'Current password is incorrect'},request=httpx.Request('POST','https://app-test/api/auth/login'))
        website.ghostel_client.public_login.side_effect = httpx.HTTPStatusError('invalid current password',request=response.request,response=response)
        changed = await client.post('/api/auth/change-password',json={'current_password':'wrong','new_password':'SyntheticOnly2!'})
        assert changed.status_code == 400
        assert (await client.get('/api/auth/me')).status_code == 200
        assert (await client.post('/api/auth/refresh')).status_code == 200
        website.ghostel_client.logout_session.assert_not_awaited()
