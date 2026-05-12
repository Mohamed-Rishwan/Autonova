import java.io.*;
import java.net.*;

public class Server {
    public static void main(String[] args) throws Exception {
        try {
            ServerSocket server = new ServerSocket(8080);
            Socket socket = server.accept();

            BufferedReader in = new BufferedReader(
                new InputStreamReader(socket.getInputStream())
            );

            String input = in.readLine();

            try (FileWriter fw = new FileWriter("data.txt", true)) {
                fw.write(input + "\n");
            }

            try {
                Runtime.getRuntime().exec("python sentiment.py " + input);
                Runtime.getRuntime().exec("process " + input);
            } catch (IOException e) {
                System.out.println("Error executing python script or process: " + e.getMessage());
            }
        } catch (BindException e) {
            System.out.println("Port 8080 is already in use: " + e.getMessage());
        } catch (IOException e) {
            System.out.println("Error reading from socket or writing to file: " + e.getMessage());
        }
    }
}