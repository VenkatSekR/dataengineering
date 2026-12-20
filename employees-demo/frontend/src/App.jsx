import { useEffect, useState } from "react";

export default function App() {
  const [employees, setEmployees] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("http://127.0.0.1:8000/employees")
      .then((response) => {
        if (!response.ok) throw new Error(`API error (${response.status})`);
        return response.json();
      })
      .then(setEmployees)
      .catch((err) => setError(err.message));
  }, []);

  return (
    <main>
      <h1>Employees</h1>
      {error ? <p className="error">{error}. Check that FastAPI and Oracle are running.</p> : (
        <table>
          <thead><tr><th>First name</th><th>Last name</th><th>Email</th></tr></thead>
          <tbody>{employees.map((person, index) => (
            <tr key={`${person.email}-${index}`}>
              <td>{person.first_name}</td><td>{person.last_name}</td><td>{person.email}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </main>
  );
}
