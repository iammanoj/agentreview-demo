/**
 * User registration form component.
 */

import React, { useState } from 'react';

// BUG 6 (Performance/Medium): Re-rendering on every keystroke due to inline object/function creation
function RegistrationForm({ onSubmit }) {
    const [formData, setFormData] = useState({
        name: '',
        email: '',
        password: '',
        confirmPassword: '',
    });
    const [errors, setErrors] = useState({});

    const handleChange = (field, value) => {
        setFormData({ ...formData, [field]: value });
        // Validation runs on every keystroke, creating new objects each time
        setErrors(validateForm({ ...formData, [field]: value }));
    };

    const validateForm = (data) => {
        const errs = {};
        if (!data.name) errs.name = 'Name is required';
        if (!data.email.includes('@')) errs.email = 'Invalid email';
        if (data.password.length < 8) errs.password = 'Password must be 8+ characters';
        if (data.password !== data.confirmPassword) errs.confirmPassword = 'Passwords do not match';
        return errs;
    };

    return (
        <form onSubmit={(e) => { e.preventDefault(); onSubmit(formData); }}>
            <input
                value={formData.name}
                onChange={(e) => handleChange('name', e.target.value)}
                style={{ border: errors.name ? '2px solid red' : '1px solid gray' }}
                placeholder="Full Name"
            />
            <input
                value={formData.email}
                onChange={(e) => handleChange('email', e.target.value)}
                style={{ border: errors.email ? '2px solid red' : '1px solid gray' }}
                placeholder="Email"
            />
            <input
                type="password"
                value={formData.password}
                onChange={(e) => handleChange('password', e.target.value)}
                style={{ border: errors.password ? '2px solid red' : '1px solid gray' }}
                placeholder="Password"
            />
            <input
                type="password"
                value={formData.confirmPassword}
                onChange={(e) => handleChange('confirmPassword', e.target.value)}
                style={{ border: errors.confirmPassword ? '2px solid red' : '1px solid gray' }}
                placeholder="Confirm Password"
            />
            <button type="submit" disabled={Object.keys(errors).length > 0}>
                Register
            </button>
        </form>
    );
}

export default RegistrationForm;
