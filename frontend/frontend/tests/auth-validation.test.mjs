import test from 'node:test';
import assert from 'node:assert/strict';
import { signInSchema, signUpSchema, authErrorMessage } from '../src/lib/auth-validation.ts';

test('credentials normalize identifiers without changing passwords', () => {
  const parsed = signInSchema.parse({method:'email', email:' Hana@Example.COM ', password:'  a password  '});
  assert.equal(parsed.email, 'hana@example.com');
  assert.equal(parsed.password, '  a password  ');
  assert.equal(signInSchema.parse({method:'phone',phoneNumber:' +251911234567 ',password:'x'}).phoneNumber, '+251911234567');
});
test('registration accepts API limits and rejects confirmation mismatches', () => {
  for (const method of ['email', 'phone']) {
    const identifier = method === 'email' ? {email:'test@example.com'} : {phoneNumber:'+251911234567'};
    const data = {method,...identifier,password:'a'.repeat(12),confirmPassword:'a'.repeat(12),displayName:' Hana '};
    assert.equal(signUpSchema.parse(data).displayName,'Hana');
    assert.equal(signUpSchema.safeParse({...data,password:'a'.repeat(11),confirmPassword:'a'.repeat(11)}).success,false);
    assert.equal(signUpSchema.safeParse({...data,password:'a'.repeat(128),confirmPassword:'a'.repeat(128)}).success,true);
    assert.equal(signUpSchema.safeParse({...data,password:'a'.repeat(129),confirmPassword:'a'.repeat(129)}).success,false);
    const mismatch = signUpSchema.safeParse({...data,confirmPassword:'different-password'});
    assert.equal(mismatch.success,false);
    assert.deepEqual(mismatch.error.issues[0].path,['confirmPassword']);
    assert.equal(signUpSchema.safeParse({...data,displayName:'n'.repeat(81)}).success,false);
  }
});
test('phone sign-in requires international format and login permits existing short passwords', () => {
  for (const phoneNumber of ['0911234567','+251 911234567','+0123','+25191123456789012']) {
    assert.equal(signInSchema.safeParse({method:'phone',phoneNumber,password:'x'}).success,false);
  }
  assert.equal(signInSchema.safeParse({method:'email',email:'test@example.com',password:'x'}).success,true);
  assert.equal(signInSchema.safeParse({method:'email',email:'test@example.com',password:''}).success,false);
  assert.equal(signInSchema.safeParse({method:'email',email:'not-an-email',password:'x'}).success,false);
});
test('unknown backend errors never leak raw details to a banner', () => {
  assert.equal(authErrorMessage('SQLITE private failure'),authErrorMessage('unavailable'));
  assert.match(authErrorMessage('try_later'),/15 minutes/);
});
